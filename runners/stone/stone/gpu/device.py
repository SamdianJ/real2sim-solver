"""Asynchronous device physics API. Use Batch for scored transitions.

All arrays, including the floating point error flags, stay on the current
Warp stream until the caller reads them. A new call overwrites the previous
observation. No goals, terminal decisions or shaping rewards are inferred.
"""

from __future__ import annotations

import warp as wp

from ..config import Task
from ..env import PackingEnv
from ..paper_stages import load_start
from . import DEFAULT_PRESET
from .actions import DeviceDrive
from .engine import Stepper


@wp.kernel(enable_backward=False)
def _health(
    flags: wp.array[int],
    bad: wp.array[int],
    pivot: wp.array[int],
    n: wp.array[int],
    obs: wp.array2d[float],
    errors: wp.array[int],
):
    w = wp.tid()
    invalid = int(0)  # noqa: RUF046, UP018 -- mutable loop variable in Warp
    for j in range(54):
        if not wp.isfinite(obs[w, j]):
            invalid = 1
    errors[w] = (
        errors[w]
        | flags[w]
        | (bad[w] << 16)
        | ((pivot[w] & 1) << 17)
        | ((pivot[w] & 2) << 19)
        | ((pivot[w] & 4) << 19)
        | ((pivot[w] & 8) << 19)
        | (int(n[0] != 80) << 18)
        | (invalid << 19)
    )


class DevicePhysics:
    """Independent CUDA worlds with device-to-device normalized controls.

    step() consumes wp.float32[B,14], returns wp.float32[B,54] and the
    accumulated wp.int32[B] error mask. Check the mask before using any
    samples. Nonfinite actions invalidate the rollout until reset. Only
    full-batch reset is exposed here. Batch also supports masked reset.
    """

    def __init__(self, count, *, settings=DEFAULT_PRESET, stage=None, device="cuda:0"):
        with PackingEnv(Task.gusset()) as env:
            if stage is None:
                env.reset(seed=0)
            else:
                load_start(stage).restore(env)
            self.initial_steps = env.steps
            self.engine = Stepper(env, count, settings, device, audit=False)
        self.device = self.engine.device
        with wp.ScopedDevice(self.device):
            self.drive = DeviceDrive(self.engine)
            self.errors = wp.zeros(count, dtype=int)
            fault = self.engine.fault
            self.pivot = fault if fault is not None else wp.zeros(count, dtype=int)

    def reset(self):
        with wp.ScopedDevice(self.device):
            self.engine.reset()
            self.errors.zero_()
            self.drive.reset()
            return self.engine.obs

    def step(self, actions):
        with wp.ScopedDevice(self.device):
            s = self.engine
            self.drive.apply(actions)
            s.launch()
            wp.launch(
                _health,
                s.n,
                [s.errors, self.drive.bad, self.pivot, s.tick, s.obs, self.errors],
            )
            return s.obs, self.errors

    def close(self):
        if self.engine is not None:
            wp.synchronize_device(self.device)
            self.engine = None
            self.drive = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
