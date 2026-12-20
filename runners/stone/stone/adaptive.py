"""Speed-triggered refinement of existing MuJoCo steps for the gusset scene.

No object state or policy input is modified. A single global simulation
timestep is used for all contacts and DOFs. The integration rule observes
carton speeds only at 25 Hz. Hold the fine timestep during incipient rebound
to avoid changing it on each bounce. Keep all hand targets and audit gates.
The fixed-step environment remains the contract for archived transitions.
"""

from __future__ import annotations

import numpy as np

from .cameras import SensorEnv
from .config import Task

DESIGNS = {"short": 4, "hold2": 2, "hold4": 4}
FRACTION = 1 / 8


class Refinement:
    """Create once per reset. Call step(env, action) once per policy interval."""

    def __init__(self, env, design="short"):
        t = env.task
        self.design = design
        self.settings = (t, t.variant(dt=t.dt / DESIGNS[design]))
        self.weights = tuple(
            np.linspace(1 / v.substeps, 1, v.substeps)[:, None] for v in self.settings
        )
        self.radius = np.linalg.norm([t.width, t.depth, t.height]) * 0.5
        self.indices = env.model.body_dofadr[np.asarray(env.audit.box_ids)][
            :, None
        ] + np.arange(6)
        self.last_fast = False
        self.slow_samples = 3
        self.substeps = 0
        self.history = []

    def step(self, env, action):
        t = self.settings[0]
        v = env.data.qvel[self.indices]
        speed = float(
            np.max(
                np.linalg.norm(v[:, :3], axis=1)
                + self.radius * np.linalg.norm(v[:, 3:], axis=1)
            )
        )
        fast = speed * t.dt > FRACTION * t.board
        if self.design == "short":
            level = int(fast or self.last_fast)
        else:
            if fast:
                self.slow_samples = 0
            elif self.slow_samples < 3:
                self.slow_samples = (
                    self.slow_samples + 1
                    if speed * t.dt < FRACTION * t.board / 3
                    else 0
                )
            level = int(self.slow_samples < 3)
        self.last_fast = fast
        setting = self.settings[level]
        self.substeps += setting.substeps
        self.history.append((speed, level))
        if env.task != t or env.model.opt.timestep != t.dt:
            raise ValueError("refinement requires the matching nominal reset")
        # The contact audit's accumulated durations and impulses must all use
        # the actual integration timestep. Control increments stay at 25 Hz.
        env.model.opt.timestep = setting.dt
        env.drive.alpha = self.weights[level]
        env.audit.t = setting
        try:
            return env.step(action)
        finally:
            env.model.opt.timestep = t.dt
            env.drive.alpha = self.weights[0]
            env.audit.t = t


class AdaptiveSensorEnv(SensorEnv):
    """Identical sensor/action contract with the hold2 integration rule.

    Use super().reset to avoid carrying timing history or model references
    between episodes, including when physical parameters are randomized.
    """

    def __init__(self, task=None, images=False, **kw):
        self.schedule = None
        super().__init__(task=task or Task.gusset(), images=images, **kw)

    def reset(self, *, seed=None, options=None):
        obs, info = super().reset(seed=seed, options=options)
        self.schedule = Refinement(self.env, design="hold2")
        return obs, info

    def step(self, action):
        if self.schedule is None:
            raise RuntimeError("reset before stepping")
        _, reward, term, trunc, info = self.schedule.step(self.env, action)
        level = self.schedule.history[-1][1]
        return (
            self.read(),
            reward,
            term,
            trunc,
            dict(info, substeps=self.schedule.settings[level].substeps),
        )
