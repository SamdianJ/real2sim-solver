"""A 25 Hz CUDA stepper for the original 14D normalized wrist commands."""

from __future__ import annotations

import time
from contextlib import ExitStack

import mujoco_warp as mw
import numpy as np
import warp as wp

from ..cameras import proprio_joints
from ..motion import Drive, motor_targets
from .bridge import PRESETS, Bridge, Settings, require_cuda
from .tape import Tape


@wp.kernel(enable_backward=False)
def _lerp(
    tick: wp.array[int],
    steps: int,
    targets: wp.array3d[wp.float64],
    ctrl: wp.array2d[float],
):
    w, k = wp.tid()
    alpha = wp.float64(tick[0] + 1) / wp.float64(steps)
    u = targets[w, 0, k]
    ctrl[w, k] = float(u + alpha * (targets[w, 1, k] - u))


@wp.kernel(enable_backward=False)
def _increment(tick: wp.array[int], remaining: wp.array[int], steps: int):
    tick[0] += 1
    remaining[0] = steps - 1 - tick[0]


@wp.kernel(enable_backward=False)
def _proprio(
    q: wp.array2d[float],
    v: wp.array2d[float],
    ctrl: wp.array2d[float],
    sens: wp.array2d[float],
    qadr: wp.array[int],
    vadr: wp.array[int],
    obs: wp.array2d[float],
):
    w, k = wp.tid()
    obs[w, k] = q[w, qadr[k]]
    obs[w, k + 14] = v[w, vadr[k]]
    obs[w, k + 28] = ctrl[w, k]
    if k < 12:
        obs[w, k + 42] = sens[w, k]


@wp.kernel(enable_backward=False)
def _collect_flags(flags: wp.array[int], bits: wp.array[int]):
    w = wp.tid()
    bits[w] = bits[w] | flags[w]


class Stepper:
    """The numerical scene. No scoring is inferred from poses in this class.

    All worlds share the same mechanical parameters, but own their integrator
    history and control targets. No stepping on CPU after reset.
    """

    def __init__(self, env, count=1, settings="baseline", device="cuda:0", audit=True):
        if type(count) is not int or count < 1:
            raise ValueError("expected a positive number of worlds")
        require_cuda(device)
        self.device = wp.get_device(device)
        self.task = env.task
        self.settings = PRESETS[settings] if isinstance(settings, str) else settings
        if not isinstance(self.settings, Settings):
            raise TypeError("invalid solver settings")
        self.n = count
        self.steps = env.task.substeps
        self.drive = Drive(env.task)
        if self.steps != 80 or self.task.dt != 0.0005 or self.task.control_dt != 0.04:
            raise ValueError("expected full C10 timing")
        self.initial = env.drive.target.copy()
        self.target = np.tile(self.initial[None], (count, 1, 1))
        self.reset_targets = self.target.copy()
        start = time.perf_counter()
        with wp.ScopedDevice(self.device):
            self.bridge = Bridge(env, count, self.settings, self.device)
            self.m, self.d = self.bridge.m, self.bridge.d
            self.tape = (
                Tape(self.bridge, self.steps, self.settings.nconmax) if audit else None
            )
            self.tick = wp.zeros(1, dtype=int)
            self.remaining = wp.zeros(1, dtype=int)
            self.errors = wp.zeros(count, dtype=int)
            self.targets = wp.empty((count, 2, 14), dtype=wp.float64)
            self.obs = wp.empty((count, 54), dtype=float)
            joints = [env.model.joint(s).id for s in proprio_joints(self.task)]
            self.qadr = wp.array(env.model.jnt_qposadr[joints], dtype=int)
            self.vadr = wp.array(env.model.jnt_dofadr[joints], dtype=int)
            self.saved = {
                k: wp.clone(getattr(self.d, k))
                for k in (
                    "qpos",
                    "qvel",
                    "time",
                    "qacc",
                    "qacc_warmstart",
                    "ctrl",
                    "sensordata",
                )
            }
            self._observe()
            self.component_solve = None
            self.fault = None
            self.jacobian = None
            self.assembly = None
            self.frames = None
            self.search_counts = None
            self.directions = None
            self.scratch = None
            with ExitStack() as stack:
                if self.settings.condition_frames:
                    from .manifold import capture

                    self.search_counts = stack.enter_context(
                        capture(
                            self.m,
                            self.d,
                            self.settings.retry_epa,
                            self.settings.multi_axis,
                            self.settings.mesh_depth,
                            self.settings.submicron,
                            self.settings.full_sat,
                            self.settings.axis_retry,
                            self.settings.bidirectional,
                        )
                    )
                if self.settings.resident:
                    from .workspace import Scratch

                    self.scratch = Scratch(
                        self.device, count, 2 + int(self.settings.loop)
                    )
                if self.settings.components:
                    from .components import ComponentSolve

                    if self.settings.schur:
                        from .schur import (
                            CoreSolve,
                            InplaceSolve,
                            PanelSolve,
                            SchurSolve,
                            TileSolve,
                        )

                        if self.settings.scheduled:
                            from .schedule import ScheduledSolve

                            solve = ScheduledSolve
                        elif self.settings.symbolic:
                            from .symbolic import SymbolicSolve

                            solve = SymbolicSolve
                        elif self.settings.tiled:
                            solve = TileSolve
                        elif self.settings.panels:
                            solve = PanelSolve
                        elif self.settings.inplace:
                            solve = InplaceSolve
                        else:
                            solve = CoreSolve if self.settings.core else SchurSolve
                        self.component_solve = solve(env.model, count)
                    else:
                        self.component_solve = ComponentSolve(env.model, count)
                    stack.enter_context(self.component_solve.capture(self.m, self.d))
                    self.fault = self.component_solve.fault
                elif self.settings.complete_frames:
                    # The stock linear solver does not own an error register.
                    # Keep identical contact checks on this control path.
                    self.fault = wp.zeros(count, dtype=int)
                if self.settings.baked:
                    from .paths import Jacobian

                    self.jacobian = Jacobian(
                        self.bridge.solver.mj_model,
                        self.m,
                        self.d,
                        self.component_solve.fault,
                    )
                    stack.enter_context(self.jacobian.capture())
                if self.settings.assembly:
                    from .assembly import Assembly

                    if self.settings.scheduled:
                        from .schedule import ScheduledAssembly

                        self.assembly = ScheduledAssembly(
                            self.m, self.d, self.component_solve
                        )
                    else:
                        self.assembly = Assembly(self.m, self.d)
                    stack.enter_context(self.assembly.capture())
                if self.settings.complete_frames:
                    from .axes import FrameCompletion

                    self.frames = FrameCompletion(
                        self.bridge.solver.mj_model,
                        self.m,
                        self.d,
                        self.fault,
                        hulls=self.settings.hull_frames,
                        orient=self.settings.orient_frames,
                    )
                    stack.enter_context(self.frames.capture())
                if not self.settings.final_direction:
                    from .directions import Directions

                    self.directions = Directions(
                        self.m,
                        self.d,
                        self.component_solve.fault,
                        before_gradient=self.settings.early_exit,
                    )
                    stack.enter_context(self.directions.capture())
                if self.scratch is not None:
                    stack.enter_context(self.scratch.scope())
                self._capture()
            if self.scratch is not None:
                self.bridge.mapping["workspace_bytes"] = self.scratch.offset
            wp.synchronize_device(self.device)
        self.build_s = time.perf_counter() - start

    def _set_prefixes(self, worlds):
        """Build heterogeneous reset buffers once, before the first step."""
        if len(worlds) != self.n or any(
            w.task != self.task or w.audit.samples != self.steps * w.steps
            for w in worlds
        ):
            raise ValueError("invalid per-world prefix")
        with wp.ScopedDevice(self.device):
            for name, buf in self.saved.items():
                fields = np.asarray(
                    [getattr(w.data, name) for w in worlds], dtype=np.float32
                )
                if fields.shape != buf.shape:
                    raise ValueError(f"unexpected shape for {name}")
                buf.assign(fields)
        self.reset_targets[:] = [w.drive.target for w in worlds]

    def _observe(self):
        d = self.d
        wp.launch(
            _proprio,
            (self.n, 14),
            [d.qpos, d.qvel, d.ctrl, d.sensordata, self.qadr, self.vadr, self.obs],
        )

    def _substep(self):
        wp.launch(
            _lerp, (self.n, 14), [self.tick, self.steps, self.targets, self.bridge.ctrl]
        )
        self.bridge.integrate(self.settings, self.task.dt)
        if self.tape is not None:
            self.tape.capture(self.d, self.tick)
        if not self.settings.direct:
            # Newton clears its flag register at the start of each call.
            wp.launch(_collect_flags, self.n, [self.d.overflow, self.errors])
        wp.launch(_increment, 1, [self.tick, self.remaining, self.steps])

    def _capture(self):
        self.multi = None
        if self.settings.loop:
            with wp.ScopedCapture() as multi:
                self.remaining.fill_(self.steps - 1)
                wp.capture_while(self.remaining, self._substep)
            self.multi = multi.graph
        with wp.ScopedCapture() as physics:
            self._substep()
        self.physics = physics.graph
        self.probe = None
        with wp.ScopedCapture() as boundary:
            mw.forward(self.m, self.d)
            if self.settings.direct:
                self.bridge.sync()
            self._observe()
            wp.launch(_collect_flags, self.n, [self.d.overflow, self.errors])
            if self.tape is not None:
                self.tape.capture(self.d, self.tick)
        self.boundary = boundary.graph

    def reset(self, mask=None):
        """Restore only at reset, including warm starts. Other worlds are untouched."""
        if mask is not None:
            mask = np.asarray(mask)
            if mask.shape != (self.n,) or mask.dtype != bool:
                raise ValueError("expected one boolean per world")
        with wp.ScopedDevice(self.device):
            all_worlds = mask is None or mask.all()
            if all_worlds and self.directions is not None:
                self.directions.counts.zero_()
            if all_worlds and self.frames is not None:
                self.frames.counts.zero_()
                self.frames.hull_counts.zero_()
            if all_worlds and self.search_counts is not None:
                self.search_counts.clear()
            mw.reset_data(
                self.m, self.d, None if all_worlds else wp.array(mask, dtype=bool)
            )
            for name, initial in self.saved.items():
                dest = getattr(self.d, name)
                if all_worlds:
                    wp.copy(dest, initial)
                else:
                    size = dest.size // self.n
                    for w in np.flatnonzero(mask):
                        offset = int(w) * size
                        wp.copy(
                            dest,
                            initial,
                            dest_offset=offset,
                            src_offset=offset,
                            count=size,
                        )
            self.target[...] = (
                self.reset_targets
                if all_worlds
                else np.where(mask[:, None, None], self.reset_targets, self.target)
            )
            self.bridge.sync()
            self._observe()
            return self.obs.numpy()

    def prepare(self, actions):
        a = np.asarray(actions, dtype=np.float64)
        if a.shape != (self.n, 14) or not np.isfinite(a).all():
            raise ValueError(f"expected ({self.n},14) finite wrist actions")
        prev = self.target.reshape(-1, 7)
        nxt = np.clip(
            prev + np.clip(a.reshape(-1, 7), -1, 1) * self.drive.increments,
            self.drive.low,
            self.drive.limit,
        )
        targets = motor_targets(np.vstack([prev, nxt]), self.task).reshape(
            2, self.n, 14
        )
        self.targets.assign(np.ascontiguousarray(targets.swapaxes(0, 1)))
        self.target[:] = nxt.reshape(self.target.shape)

    def launch(self):
        self.tick.zero_()
        self.d.overflow.zero_()
        self.errors.zero_()
        if self.fault is not None:
            self.fault.zero_()
        if self.multi is not None:
            wp.capture_launch(self.multi)
        else:
            for _ in range(self.steps - 1):
                wp.capture_launch(self.physics)
        wp.capture_launch(self.physics if self.probe is None else self.probe)
        wp.capture_launch(self.boundary)

    def step(self, actions):
        with wp.ScopedDevice(self.device):
            self.prepare(actions)
            self.launch()
            obs = self.obs.numpy()
            if self.fault is not None and self.fault.numpy().any():
                raise FloatingPointError(
                    "invalid Newton pivot, contact path, direction guard or unresolved contact frame"
                )
            if self.tick.numpy()[0] != self.steps:
                raise RuntimeError("incomplete CUDA control interval")
            return obs
