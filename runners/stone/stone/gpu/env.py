"""Strict, sensor-only Stone GPU environments with the CPU task's reward.

Only the simulator runs on CUDA. The reference contact evaluator and reward
run on the host so training and validation use exactly the same gate.
"""

from __future__ import annotations

from copy import copy
from types import SimpleNamespace
from typing import ClassVar

import gymnasium as gym
import mujoco as mj
import numpy as np
import warp as wp

from ..config import Task
from ..env import PackingEnv
from ..motion import Drive
from ..paper_stages import load_start
from ..prefix import Prefix
from ..rollout import bodies
from . import DEFAULT_PRESET
from .engine import Stepper
from .record import FrameAudit


class _ReadbackDrive(Drive):
    """Replace only the integration part of PackingEnv.step with GPU evidence."""

    frame = None

    def apply(self, model, data, action, monitor):
        if self.frame is None:
            raise RuntimeError("no pending GPU interval")
        self.frame.apply(monitor)
        self.frame = None


class Batch:
    """Synchronous CUDA worlds. Call reset(mask) on finished worlds before stepping.

    reset returns a [B,54] array and B info dicts. step takes [B,14] actions,
    returning arrays (proprio, reward, terminated, truncated) and B info dicts.
    Pass one stage or a sequence with one stage per world. Each world resets
    to its own fixed verified prefix. None starts from a settled tray stack.
    """

    def __init__(
        self,
        count=1,
        *,
        settings=DEFAULT_PRESET,
        stage=None,
        device="cuda:0",
        evaluator="window",
    ):
        if evaluator not in ("reference", "window", "verify"):
            raise ValueError("choose a reference, window or verify contact evaluator")
        if type(count) is not int or count < 1:
            raise ValueError("expected a positive number of worlds")
        self.evaluator = evaluator
        self.count = count
        self.stage = stage
        stages = tuple(stage) if isinstance(stage, (list, tuple)) else (stage,) * count
        if len(stages) != count or any(
            x is not None and not isinstance(x, str) for x in stages
        ):
            raise ValueError("expected one stage name or None per CUDA world")
        model_env = PackingEnv(Task.gusset())
        bank = {}
        for name in dict.fromkeys(stages):
            if name is None:
                model_env.reset(seed=0)
                bank[name] = Prefix.capture(model_env)
            else:
                bank[name] = load_start(name)
        self.starts = [bank[name] for name in stages]
        self.start = self.starts[0]
        self.start.restore(model_env)
        self.engine = Stepper(model_env, count, settings, device)
        self.worlds = []
        for start in self.starts:
            # Share only the immutable model and geometry lookup tables.
            e = copy(model_env)
            e.data = mj.MjData(e.model)
            e.drive = _ReadbackDrive(e.task)
            e.audit = copy(model_env.audit)
            e.audit.data = e.data
            start.restore(e)
            self.worlds.append(e)
        if len(bank) > 1:
            self.engine._set_prefixes(self.worlds)
        self.initialized = False
        self.finished = np.ones(count, dtype=bool)
        self.end_contacts = [None] * count
        self.keep_samples = False
        self.last_samples = None

    def reset(self, mask=None):
        if mask is None:
            mask = np.ones(self.count, dtype=bool)
        mask = np.asarray(mask)
        if mask.shape != (self.count,) or mask.dtype != bool:
            raise ValueError("expected one boolean per world")
        if not self.initialized and not mask.all():
            raise RuntimeError("reset all worlds on first use")
        self.initialized = True
        self.last_samples = None
        obs = self.engine.reset(mask)
        for i in np.flatnonzero(mask):
            self.starts[i].restore(self.worlds[i])
            self.end_contacts[i] = None
        self.finished[mask] = False
        return obs, [e._info() for e in self.worlds]

    def step(self, actions):
        if self.finished.any():
            raise RuntimeError("reset all finished worlds before stepping")
        actions = np.asarray(actions)
        return self._consume(actions, self.engine.step(actions))

    def _consume(self, actions, obs):
        """Score a completed CUDA interval, also used to check device rewards."""
        s = self.engine
        with wp.ScopedDevice(s.device):
            samples = s.tape.read()
            if self.keep_samples:
                self.last_samples = samples
            qvel = s.d.qvel.numpy()
            cvel = s.d.cvel.numpy()
            dev_time = s.d.time.numpy()
            flags = s.errors.numpy()
        rewards, terms, truncs, infos = [], [], [], []
        for i, e in enumerate(self.worlds):
            data = e.data
            data.qvel[:] = qvel[i]
            data.cvel[:] = cvel[i]
            data.ctrl[:] = obs[i, 28:42]
            data.sensordata[:] = obs[i, 42:]
            frame = FrameAudit(e, tuple(v[i] for v in samples), self.evaluator)
            e.drive.frame = frame
            e.drive.target[:] = s.target[i]
            _, r, t, tr, info = e.step(actions[i])
            if frame.flags != int(flags[i]):
                raise RuntimeError("overflow telemetry mismatch")
            self.end_contacts[i] = frame.end_contacts
            info.update(
                gpu_flags=frame.flags,
                recorder_flags=frame.status,
                peak_contacts=int(frame.stats[:, 4].max()),
                peak_constraints=int(frame.stats[:, 1].max()),
                peak_iterations=int(frame.stats[:, 2].max()),
                gpu_time_s=float(dev_time[i]),
                sim_time_s=float(data.time),
                gpu_time_drift_s=float(dev_time[i]) - float(data.time),
            )
            rewards.append(r)
            terms.append(t)
            truncs.append(tr)
            infos.append(info)
        self.finished[:] = np.logical_or(terms, truncs)
        return obs, np.asarray(rewards), np.asarray(terms), np.asarray(truncs), infos

    def touch(self, i=0):
        e = self.worlds[i]
        c = self.end_contacts[i]
        if c is None:
            return bodies(e)
        view = SimpleNamespace(
            model=e.model, task=e.task, audit=e.audit, data=SimpleNamespace(contact=c)
        )
        return bodies(view)

    def close(self):
        if self.engine is not None:
            wp.synchronize_device(self.engine.device)
            for e in self.worlds:
                e.close()
            self.engine = None
            self.last_samples = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class _View:
    """Optional RGB readback. The display never steps or scores a world."""

    def __init__(self, batch, camera, width, height):
        m = batch.worlds[0].model
        if (
            not isinstance(camera, str)
            or mj.mj_name2id(m, mj.mjtObj.mjOBJ_CAMERA, camera) < 0
        ):
            raise ValueError("choose a named camera from the full Stone model")
        if not (
            type(width) is int
            and type(height) is int
            and 0 < width <= m.vis.global_.offwidth
            and 0 < height <= m.vis.global_.offheight
        ):
            raise ValueError("image dimensions exceed the Stone framebuffer")
        self.model = m
        self.camera = camera
        self.size = width, height
        self.renderer = None
        self.display = None

    def render(self, batch):
        if not batch.initialized or batch.engine is None:
            raise RuntimeError("render requires a reset and open environment")
        if self.renderer is None:
            width, height = self.size
            self.display = mj.MjData(self.model)
            self.renderer = mj.Renderer(
                self.model, height=height, width=width, max_geom=3000
            )
        frames = []
        # Read the live post-integration coordinates, even on the very first
        # frame after a partial reset. Rebuild *only* visual transforms on
        # the full model. No CPU collisions, force solve or state writes.
        with wp.ScopedDevice(batch.engine.device):
            coordinates = batch.engine.d.qpos.numpy()
        for q in coordinates:
            self.display.qpos[:] = q
            mj.mj_fwdKinematics(self.model, self.display)
            self.renderer.update_scene(self.display, camera=self.camera)
            frames.append(self.renderer.render().copy())
        return tuple(frames)

    def close(self):
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = self.display = None


class GPUEnv(gym.Env):
    """Drop-in 54D proprioception Gymnasium interface. No privileged labels."""

    metadata: ClassVar[dict] = {"render_modes": ["rgb_array"], "render_fps": 25}

    def __init__(
        self,
        *,
        settings=DEFAULT_PRESET,
        stage=None,
        device="cuda:0",
        render_mode=None,
        camera="overview",
        width=800,
        height=600,
        evaluator="window",
    ):
        super().__init__()
        if render_mode not in (None, "rgb_array"):
            raise ValueError("expected None or rgb_array")
        self.render_mode = render_mode
        self.batch = Batch(
            1, settings=settings, stage=stage, device=device, evaluator=evaluator
        )
        self.view = _View(self.batch, camera, width, height) if render_mode else None
        self.action_space = self.batch.worlds[0].action_space
        self.observation_space = _space()

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if options:
            raise ValueError("supply a fixed stage at construction")
        x, info = self.batch.reset()
        return {"proprio": x[0]}, info[0]

    def step(self, action):
        x, r, t, tr, info = self.batch.step(np.asarray(action)[None])
        return {"proprio": x[0]}, float(r[0]), bool(t[0]), bool(tr[0]), info[0]

    def render(self):
        return self.view.render(self.batch)[0] if self.view else None

    def close(self):
        if self.view:
            self.view.close()
        self.batch.close()


def _space():
    return gym.spaces.Dict(
        proprio=gym.spaces.Box(-np.inf, np.inf, (54,), dtype=np.float32)
    )


class GPUVectorEnv(gym.vector.VectorEnv):
    """A single Newton model and CUDA graph shared by N independent worlds.

    The auto-reset mode is DISABLED. Consume terminal observations, then use
    reset(options={"reset_mask": terminated | truncated}) before stepping again.
    """

    metadata: ClassVar[dict] = {
        "render_modes": ["rgb_array"],
        "render_fps": 25,
        "autoreset_mode": gym.vector.AutoresetMode.DISABLED,
    }

    def __init__(
        self,
        num_envs,
        *,
        settings=DEFAULT_PRESET,
        stage=None,
        device="cuda:0",
        evaluator="window",
        render_mode=None,
        camera="overview",
        width=800,
        height=600,
    ):
        super().__init__()
        if render_mode not in (None, "rgb_array"):
            raise ValueError("expected None or rgb_array")
        self.render_mode = render_mode
        self.num_envs = num_envs
        self.batch = Batch(
            num_envs, settings=settings, stage=stage, device=device, evaluator=evaluator
        )
        self.view = _View(self.batch, camera, width, height) if render_mode else None
        self.single_action_space = self.batch.worlds[0].action_space
        self.single_observation_space = _space()
        self.action_space = gym.vector.utils.batch_space(
            self.single_action_space, self.num_envs
        )
        self.observation_space = gym.vector.utils.batch_space(
            self.single_observation_space, self.num_envs
        )

    def _infos(self, rows, mask=None):
        result = {}
        for i, row in enumerate(rows):
            if mask is None or mask[i]:
                result = self._add_info(result, row, i)
        return result

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        options = options or {}
        if set(options) - {"reset_mask"}:
            raise ValueError(
                "only reset_mask is supported, provide stage at construction"
            )
        mask = options.get("reset_mask")
        obs, info = self.batch.reset(mask)
        return {"proprio": obs}, self._infos(info, mask)

    def step(self, actions):
        obs, r, term, trunc, infos = self.batch.step(actions)
        return {"proprio": obs}, r, term, trunc, self._infos(infos)

    def render(self):
        return self.view.render(self.batch) if self.view else None

    def close_extras(self, **kwargs):
        if getattr(self, "view", None):
            self.view.close()
        if hasattr(self, "batch"):
            self.batch.close()
