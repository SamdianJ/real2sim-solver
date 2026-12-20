"""Scored Warp rollouts with same-step resets on CUDA.

The policy consumes float32[B,54] proprioception only. Every transition
returns reward, terminated, truncated and diagnostics on the same device.
All returned buffers are reused. Clone them when retaining transitions.
"""

from __future__ import annotations

from hashlib import sha256

import mujoco_warp as mw
import warp as wp

from ..motion import motor_targets
from . import DEFAULT_PRESET
from .actions import DeviceDrive
from .device import _health
from .env import Batch
from .score import DeviceScore, Outcome


@wp.kernel(enable_backward=False)
def _reset_field(
    mask: wp.array[bool],
    initial: wp.array2d[float],
    dest: wp.array2d[float],
):
    w, i = wp.tid()
    if mask[w]:
        dest[w, i] = initial[w, i]


@wp.kernel(enable_backward=False)
def _reset_drive(
    mask: wp.array[bool],
    pose0: wp.array2d[wp.float64],
    motor0: wp.array2d[wp.float64],
    pose: wp.array2d[wp.float64],
    motor: wp.array3d[wp.float64],
    bad: wp.array[int],
):
    w, k = wp.tid()
    if mask[w]:
        if k == 0:
            bad[w] = 0
        pose[w, k] = pose0[w, k]
        motor[w, 0, k] = motor0[w, k]
        motor[w, 1, k] = motor0[w, k]


@wp.kernel(enable_backward=False)
def _diagnostics(
    rows: wp.array[Outcome],
    mask: wp.array[bool],
    success: wp.array[bool],
    packed: wp.array[int],
    integrity: wp.array[bool],
    spilled: wp.array[bool],
    reset_any: wp.array[int],
):
    w = wp.tid()
    success[w] = rows[w].success != 0
    packed[w] = rows[w].packed
    integrity[w] = rows[w].integrity != 0
    spilled[w] = rows[w].spilled != 0
    if mask[w]:
        wp.atomic_or(reset_any, 0, 1)


class _TensorDriver:
    """Use a Batch's stepper, with no host scoring in the rollout loop."""

    def __init__(self, batch):
        s = self.engine = batch.engine
        self.device = s.device
        self.count = n = s.n
        self.initial_sha256 = tuple(
            sha256(x.state.tobytes()).hexdigest() for x in batch.starts
        )
        self.ready = False
        with wp.ScopedDevice(s.device):
            self.drive = DeviceDrive(s)
            self.score = DeviceScore(batch.worlds)
            self.action = wp.empty((n, 14), dtype=float)
            self.pose0 = wp.array(s.reset_targets.reshape(n, 14), dtype=wp.float64)
            first = motor_targets(s.reset_targets.reshape(-1, 7), s.task).reshape(n, 14)
            self.motor0 = wp.array(first, dtype=wp.float64)
            self.any_reset = wp.zeros(1, dtype=int)
            self.final = wp.empty_like(s.obs)
            self.success = wp.empty(n, dtype=bool)
            self.packed = wp.empty(n, dtype=int)
            self.integrity = wp.empty(n, dtype=bool)
            self.spilled = wp.empty(n, dtype=bool)
            self.errors = wp.zeros(n, dtype=int)
            self.fault = s.fault if s.fault is not None else wp.zeros(n, dtype=int)
            self.info = {
                "final_observation": self.final,
                "is_success": self.success,
                "packed": self.packed,
                "integrity": self.integrity,
                "spilled": self.spilled,
                "errors": self.errors,
            }
            with wp.ScopedCapture() as pre:
                self.drive.apply(self.action)
            self.controls = pre.graph
            with wp.ScopedCapture() as post:
                self._evaluate()
            self.evaluate = post.graph
            with wp.ScopedCapture() as reset:
                self._restore()
            self.restore = reset.graph
            with wp.ScopedCapture() as automatic:
                wp.capture_if(self.any_reset, self._restore)
            self.automatic = automatic.graph

    def _restore(self):
        s = self.engine
        mask = self.score.mask
        mw.reset_data(s.m, s.d, mask)
        for key, initial in s.saved.items():
            dest = getattr(s.d, key)
            width = dest.size // self.count
            shape = (self.count, width)
            wp.launch(
                _reset_field, shape, [mask, initial.reshape(shape), dest.reshape(shape)]
            )
        wp.launch(
            _reset_drive,
            (self.count, 14),
            [
                mask,
                self.pose0,
                self.motor0,
                self.drive.pose,
                self.drive.motor,
                self.drive.bad,
            ],
        )
        self.score.restore(mask)
        s.bridge.sync()
        s._observe()

    def _evaluate(self):
        s = self.engine
        self.errors.zero_()
        self.any_reset.zero_()
        wp.copy(self.final, s.obs)
        wp.launch(
            _health,
            self.count,
            [s.errors, self.drive.bad, self.fault, s.tick, s.obs, self.errors],
        )
        self.score.evaluate(s.tape, s.d.qvel, s.d.cvel, self.action, self.errors)
        wp.launch(
            _diagnostics,
            self.count,
            [
                self.score.results,
                self.score.mask,
                self.success,
                self.packed,
                self.integrity,
                self.spilled,
                self.any_reset,
            ],
        )

    def reset(self):
        """Explicit full reset. Individual finished worlds restart automatically."""
        with wp.ScopedDevice(self.device):
            self.score.mask.fill_(True)
            wp.capture_launch(self.restore)
            self.errors.zero_()
            self.ready = True
            return self.engine.obs

    def _advance(self, actions):
        if not self.ready:
            raise RuntimeError("reset before stepping")
        if (
            not isinstance(actions, wp.array)
            or actions.dtype != wp.float32
            or actions.shape != (self.count, 14)
            or actions.device != self.device
            or not actions.is_contiguous
        ):
            raise ValueError(
                "expected a contiguous float32[B,14] Warp array on the simulation device"
            )
        wp.copy(self.action, actions)
        wp.capture_launch(self.controls)
        self.engine.launch()
        wp.capture_launch(self.evaluate)

    def step(self, actions):
        """Advance and reset finished worlds, leaving final_observation intact."""
        with wp.ScopedDevice(self.device):
            self._advance(actions)
            wp.capture_launch(self.automatic)
            k = self.score
            return self.engine.obs, k.reward, k.terminated, k.truncated, self.info


class TensorEnv(_TensorDriver):
    """Asynchronous GPU training path. Use one stream per mutable environment.

    Use the same device and stream for policy and environment or order accesses
    with events. A nonzero info["errors"] marks an unusable transition. Ordinary
    task failures, including integrity penalties, are distinct from such faults.
    Use info["final_observation"] to bootstrap timeouts. step() returns the next
    episode's initial observation for each terminated or truncated world.
    """

    def __init__(self, count, *, settings=DEFAULT_PRESET, stage=None, device="cuda:0"):
        batch = Batch(count, settings=settings, stage=stage, device=device)
        try:
            super().__init__(batch)
            # No CPU world or reward calculator is retained during training.
            batch.engine = None
            for e in batch.worlds:
                e.close()
        finally:
            batch.close()

    def close(self):
        if self.engine is not None:
            wp.synchronize_device(self.device)
            self.ready = False
            self.engine = None
            self.drive = None
            self.controls = self.evaluate = self.restore = self.automatic = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
