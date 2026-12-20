"""Actuator commands shared by the RL and reference policies."""

import mujoco
import numpy as np

from .scene import HOME, LIMITS, RATES

LOW, HIGH = np.array(LIMITS, dtype=np.float64).T
SPEED = np.array(RATES)


def motor_targets(pose, task=None):
    if task and task.hand == "2f85":
        from .linkage import targets

        return targets(pose)
    q = np.empty((2, 7))
    q[:, :5] = pose[:, :5]
    q[:, 5:] = pose[:, 5, None] / 2
    return q.ravel()


class Drive:
    def __init__(self, t):
        self.task = t
        self.target = np.array(HOME, dtype=float)
        self.target[:, 5] = np.minimum(self.target[:, 5], t.max_gap)
        self.limit = HIGH.copy()
        self.low = LOW.copy()
        self.limit[5] = t.max_gap
        self.rates = SPEED.copy()
        if t.hand == "2f85":
            self.rates[5] = 0.14
        if t.wrist_roll:
            self.target = np.column_stack([self.target, np.zeros(2)])
            self.low = np.append(self.low, -1.45)
            self.limit = np.append(self.limit, 1.45)
            self.rates = np.append(self.rates, 2.1)
        self.increments = self.rates * t.control_dt
        self.alpha = np.linspace(1 / t.substeps, 1, t.substeps)[:, None]

    def apply(self, model, data, action, monitor=None):
        a = np.asarray(action, dtype=float).reshape(self.target.shape)
        if not np.isfinite(a).all():
            raise ValueError("non-finite action")
        prev = motor_targets(self.target, self.task)
        self.target = np.clip(
            self.target + np.clip(a, -1, 1) * self.increments, self.low, self.limit
        )
        nxt = motor_targets(self.target, self.task)
        for ctrl in prev + self.alpha * (nxt - prev):
            data.ctrl[:] = ctrl
            mujoco.mj_step(model, data)
            if monitor is not None:
                monitor()
        mujoco.mj_forward(model, data)
