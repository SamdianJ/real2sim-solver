"""Two-decision grasp-and-erect curriculum for StonePackingGusset.

Each action selects a wrist waypoint parameter. Both decisions execute ordinary
rate-limited 14D commands in PackingEnv. No state, impulse, joint, trajectory
file or external force is supplied to the solver by the policy.
"""

from __future__ import annotations

from math import cos, sin
from typing import ClassVar

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .cameras import CameraBank
from .config import Task
from .env import PackingEnv
from .fold_control import PaperTeacher
from .fold_evidence import widths
from .gusset import dimensions
from .policy import at

# Same geometric arc as the teacher. The second decision selects how far the
# hands follow this arc before unloading. Early disengagement can let it close.
DEPTH_MM = (-1.0, 1.0, 3.0, 5.0)
ARC = np.linspace(0.15, 1.55, 14)
STOPS = (5, 7, 10, 14)
VISION = (
    "long_edge",
    "short_edge",
    "low_blue",
    "high_blue",
    "left_blue",
    "right_blue",
    "mean_u",
    "mean_v",
    "bottom",
    "top",
)
CHANNELS = (
    ("stage", "last_depth_mm")
    + tuple(f"{s}_{k}" for s in ("left", "right") for k in VISION)
    + tuple(
        f"{s}_{k}"
        for s in ("left", "right")
        for k in ("Fx", "Fy", "Fz", "Tx", "Ty", "Tz")
    )
)


def visual(rgb, side):
    a, b = widths(rgb, side)
    r, g, u = np.moveaxis(rgb.astype(np.int16), -1, 0)
    m = (u > r + 28) & (u > g + 11.2) & (u > 60)
    if side == "left":
        m = m[:, ::-1]
    v, h = np.nonzero(m)
    return [
        a,
        b,
        m[128:].mean() * 128,
        m[:128].mean() * 128,
        m[:, :128].mean() * 128,
        m[:, 128:].mean() * 128,
        h.mean() if len(h) else 0.0,
        v.mean() if len(v) else 0.0,
        np.percentile(v, 90) if len(v) else 0.0,
        np.percentile(v, 10) if len(v) else 0.0,
    ]


def observation(env, stage, last):
    """Only rendered pixels, two wrist wrenches and the previous action."""
    bank = CameraBank(env.model, 256)
    try:
        image = [
            visual(bank.capture(env.data, s + "_camera"), s) for s in ("left", "right")
        ]
    finally:
        bank.close()
    return np.array(
        [stage, last, *image[0], *image[1], *env.data.sensordata], dtype=np.float32
    )


def task_for(seed, variation=0.035):
    # This envelope deliberately includes earlier and later folded states.
    # It is a training stress distribution, not a measured production prior.
    rng = np.random.default_rng(seed)
    return Task.gusset(
        start="folded",
        short_fold=rng.uniform(0.136, 0.216),
        material_variation=variation,
        jitter_xy=0.00035,
        jitter_yaw=0.001,
    )


class OpeningEnv(gym.Env):
    """A tabletop subtask. The full 14D environment has no automatic phases."""

    metadata: ClassVar[dict] = {"render_modes": ["rgb_array"], "render_fps": 25}

    def __init__(self, task=None, render_mode=None, variation=0.035):
        super().__init__()
        if task is not None and (
            task.start != "folded" or not task.gussets or task.hand != "2f85"
        ):
            raise ValueError("OpeningEnv needs a folded gusset scene")
        if not 0 <= variation <= 0.1:
            raise ValueError("expected 0..0.1 material variation")
        self.fixed = task
        self.variation = variation
        self.action_space = spaces.Discrete(len(DEPTH_MM))
        self.observation_space = spaces.Box(
            -np.inf, np.inf, (len(CHANNELS),), np.float32
        )
        self.render_mode = render_mode
        self.base = None
        self.finished = True

    def pair(self, half, z):
        # Known station and nominal fixture angle. Layout jitter is not read back.
        x, y, yaw = self.base.task.tray_start
        return [[*at((x, y), yaw, s * half, 0.0, z), yaw, 0.0, 0.004] for s in (-1, 1)]

    def setup(self):
        t = self.base.task
        pos = t.tray_x / 2 - t.tray_h - 0.035
        for phase, z, duration in [
            ("above folds", 0.45, 1.05),
            ("reach inside", 0.085, 1.2),
            ("seat fingers", 0.027, 0.60),
        ]:
            yield from self.driver.move(phase, duration, *self.pair(pos, z))

    def stroke(self, start, end, withdraw=False):
        t = self.base.task
        rx, _, e, _ = dimensions(t)
        for th in ARC[start:end]:
            px = rx - t.tray_h * cos(th) - e * sin(th) - 0.008
            pz = (
                t.floor
                + t.board / 2
                + e * (1 - cos(th))
                + t.tray_h * sin(th)
                + t.pad_length / 2
                - self.depth * 0.001
            )
            duration = 0.20 if th < 0.79 else 0.315 if th < 1.23 else 0.238
            yield from self.driver.move(
                f"spread {th:.2f}", duration, *self.pair(px, pz)
            )
        if withdraw:
            yield from self.driver.move("back off", 0.45, *self.pair(0.15, 0.10))
            yield from self.driver.move("clear tray", 1.10, *self.pair(0.15, 0.46))
            yield from self.driver.move("rest", 0.24)

    def run_segment(self, commands):
        for a in commands:
            self.commands.append(a.copy())
            _, _, term, trunc, _ = self.base.step(a)
            if term or trunc:
                return False
        return True

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.close()
        if seed is None:
            seed = int(self.np_random.integers(0, 2**31))
        t = self.fixed or task_for(seed, self.variation)
        self.base = PackingEnv(t, render_mode=self.render_mode)
        self.base.reset(seed=seed)
        self.driver = PaperTeacher(self.base)
        self.stage = 0
        self.depth = 0.0
        self.commands = []
        self.finished = False
        if not self.run_segment(self.setup()):
            raise RuntimeError("failed approach before the first decision")
        return observation(self.base, 0, 0.0), self.info()

    def info(self):
        e = self.base
        success = bool(
            self.stage == 2
            and e.open
            and e.flat
            and e.hands_off
            and e.audit.setup
            and e.audit.integrity
            and not e.spilled
            and e.audit.free_open_s >= 0.5
        )
        return {
            "is_success": success,
            "integrity": bool(e.audit.integrity),
            "control_steps": e.steps,
            "max_pad_N": float(e.audit.peak_tray_pad),
            "free_open_s": float(e.audit.free_open_s),
            "outcome": "open"
            if success
            else "invalid"
            if not e.audit.integrity
            else "unopened"
            if self.finished
            else "running",
        }

    def step(self, action):
        if self.finished:
            raise RuntimeError("call reset before step")
        if not self.action_space.contains(action):
            raise ValueError("action must be an integer 0..3")
        if self.stage == 0:
            self.depth = DEPTH_MM[int(action)]
            ok = self.run_segment(self.stroke(0, 4))
        else:
            ok = self.run_segment(self.stroke(4, STOPS[int(action)], True))
        self.stage += 1
        self.finished = self.stage == 2 or not ok
        info = self.info()
        reward = 0.0
        if self.finished:
            # Distinguish damaging commands from a clean miss. Prefer small loads.
            reward = (
                1.0 if info["is_success"] else -0.65 if not info["integrity"] else -0.15
            )
            reward -= 0.12 * min(1.0, info["max_pad_N"] / 60)
        obs = observation(self.base, self.stage, self.depth)
        return obs, float(reward), self.finished, False, info

    def render(self):
        return self.base.render() if self.base is not None else None

    def close(self):
        if self.base is not None:
            self.base.close()
            self.base = None
