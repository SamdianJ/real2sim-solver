"""Sample live CUDA Newton systems without changing the production stepper.

Run one 25 Hz control period from each of eight archived physical starts.
The graph records actual directions and branch decisions. This is an
instrumented numerical test, never used for timing.
"""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import numpy as np
import warp as wp
from mujoco_warp._src import solver, types

from ..v41 import digest
from . import BATCH_PRESET, DEFAULT_PRESET, NATIVE_PRESET
from .bridge import require_cuda, versions
from .components import LOCK
from .engine import Stepper
from .env import Batch
from .rebuild import COLUMNS, DOF, ELLIPSE
from .stats import write
from .systems import DECISIONS, DIM, LIMIT, SLOTS, STAGES, TICKS, audit, inputs
from .verify_kernels import check_structure


@wp.kernel(enable_backward=False)
def _rows(
    tick: wp.array[int],
    niter: wp.array[int],
    inactive: wp.array[bool],
    iteration: bool,
    nefc: wp.array[int],
    kind: wp.array2d[int],
    state: wp.array2d[int],
    regularizer: wp.array2d[float],
    jaref: wp.array2d[float],
    force: wp.array2d[float],
    aref: wp.array2d[float],
    loss: wp.array2d[float],
    ids: wp.array2d[int],
    friction: wp.array[types.vec5],
    scale: wp.array[float],
    addr: wp.array2d[int],
    widths: wp.array2d[int],
    offsets: wp.array2d[int],
    columns: wp.array3d[int],
    values: wp.array3d[float],
    count: wp.array2d[int],
    rows: wp.array4d[float],
    jac: wp.array4d[float],
):
    w, r = wp.tid()
    if inactive[w] or tick[0] < 79 or r >= nefc[w]:
        return
    layer = niter[w] + int(iteration)
    if layer >= SLOTS:
        return
    frame = tick[0] - 79
    slot = frame * SLOTS + layer
    rows[w, slot, r, 0] = float(kind[w, r])
    rows[w, slot, r, 1] = float(state[w, r])
    rows[w, slot, r, 2] = regularizer[w, r]
    rows[w, slot, r, 3] = jaref[w, r]
    rows[w, slot, r, 4] = force[w, r]
    rows[w, slot, r, 5] = aref[w, r]
    if kind[w, r] == DOF:
        rows[w, slot, r, 6] = loss[w, r]
    elif kind[w, r] == ELLIPSE:
        c = ids[w, r]
        rows[w, slot, r, 7] = friction[c][0]
        rows[w, slot, r, 8] = friction[c][1]
        rows[w, slot, r, 9] = scale[w % scale.shape[0]]
        rows[w, slot, r, 10] = float(addr[c, 0])
    if layer == 0:
        # Gather independent rows. No jtdaj block IDs, shared column
        # assumptions, symbolic plan, or DOF friction shortcut.
        if r == 0:
            count[w, frame] = nefc[w]
        for i in range(widths[w, r]):
            k = offsets[w, r] + i
            jac[w, frame, r, columns[w, 0, k]] = values[w, 0, k]


@wp.kernel(enable_backward=False)
def _before(
    tick: wp.array[int],
    niter: wp.array[int],
    inactive: wp.array[bool],
    ma: wp.array2d[float],
    smooth: wp.array2d[float],
    constraint: wp.array2d[float],
    grad: wp.array2d[float],
    h: wp.array3d[float],
    tree: wp.array[int],
    strips: wp.array2d[int],
    scheduled: bool,
    iteration: bool,
    factored: wp.array[int],
    captured: wp.array2d[int],
    upper: wp.array4d[float],
    rhs: wp.array4d[float],
    m_index: wp.array2d[int],
    m: wp.array2d[float],
    qacc: wp.array2d[float],
    mass: wp.array4d[float],
    accel: wp.array3d[float],
):
    w, i, lane = wp.tid()
    if inactive[w]:
        return
    if i == 0 and lane == 0:
        wp.atomic_add(factored, w, 1)
    layer = niter[w] + int(iteration)
    if tick[0] < 79 or layer >= SLOTS:
        return
    slot = (tick[0] - 79) * SLOTS + layer
    if lane == 0:
        if i == 0:
            wp.atomic_add(captured, w, slot, 1)
        rhs[w, slot, i, 0] = ma[w, i]
        rhs[w, slot, i, 1] = smooth[w, i]
        rhs[w, slot, i, 2] = constraint[w, i]
        rhs[w, slot, i, 3] = grad[w, i]
        accel[w, slot, i] = qacc[w, i]
    for j in range(i + lane, DIM, 32):
        if layer == 0 and m_index[j, i] >= 0:
            mass[w, tick[0] - 79, i, j] = m[w, m_index[j, i]]
        # The scheduled path deliberately leaves structurally zero blocks
        # uninitialized. Never include unused scratch in a matrix.
        if (
            scheduled
            and tree[i] != tree[j]
            and (strips[w, tree[i]] & (1 << tree[j])) == 0
        ):
            continue
        upper[w, slot, i, j] = h[w, i, j]


@wp.kernel(enable_backward=False)
def _after(
    tick: wp.array[int],
    niter: wp.array[int],
    inactive: wp.array[bool],
    search: wp.array2d[float],
    iteration: bool,
    direction: wp.array3d[float],
):
    w, k = wp.tid()
    layer = niter[w] + int(iteration)
    if not inactive[w] and tick[0] >= 79 and layer < SLOTS:
        slot = (tick[0] - 79) * SLOTS + layer
        direction[w, slot, k] = search[w, k]


@wp.kernel(enable_backward=False)
def _decision(
    tick: wp.array[int],
    niter: wp.array[int],
    previous: wp.array[bool],
    done: wp.array[bool],
    scale: wp.array[float],
    tolerance: wp.array[float],
    alpha: wp.array[float],
    improvement: wp.array[float],
    grad_dot: wp.array[float],
    decrement: wp.array[float],
    skip: wp.array[bool],
    factored: wp.array[int],
    ma: wp.array2d[float],
    smooth: wp.array2d[float],
    constraint: wp.array2d[float],
    search: wp.array2d[float],
    log: wp.array4d[float],
    bad: wp.array[int],
):
    w = wp.tid()
    if previous[w]:
        if factored[w] != 0 or not done[w]:
            wp.atomic_or(bad, w, 1)
        return
    t = tick[0]
    k = niter[w] - 1
    if k < 0 or k >= LIMIT or t < 0 or t >= 81:
        wp.atomic_or(bad, w, 2)
        return
    if log[w, t, k, 0] != 0.0:
        wp.atomic_or(bad, w, 4)
    norm = wp.float64(0.0)
    dec = wp.float64(0.0)
    for j in range(DIM):
        g = ma[w, j] - smooth[w, j] - constraint[w, j]
        norm += wp.float64(g) * wp.float64(g)
        if factored[w] == 1:
            dec -= wp.float64(g) * wp.float64(search[w, j])
    log[w, t, k, 0] = scale[w]
    log[w, t, k, 1] = tolerance[w % tolerance.shape[0]]
    log[w, t, k, 2] = alpha[w]
    log[w, t, k, 3] = improvement[w]
    log[w, t, k, 4] = grad_dot[w]
    log[w, t, k, 5] = decrement[w]
    log[w, t, k, 6] = float(skip[w])
    log[w, t, k, 7] = float(factored[w])
    log[w, t, k, 8] = float(done[w])
    log[w, t, k, 9] = float(norm)
    log[w, t, k, 10] = float(dec)


class Probe:
    """Diagnostic storage is allocated outside the graph's scratch allocator."""

    def __init__(self):
        n = len(STAGES)
        self.bad = wp.zeros(n, dtype=int)
        self.previous = wp.empty(n, dtype=bool)
        self.factored = wp.zeros(n, dtype=int)
        self.gates = wp.zeros((n, 81, LIMIT, len(DECISIONS)), dtype=float)
        shape = (n, len(TICKS) * SLOTS)
        self.captured = wp.zeros(shape, dtype=int)
        self.upper = wp.zeros((*shape, DIM, DIM), dtype=float)
        self.rhs = wp.zeros((*shape, DIM, 4), dtype=float)
        self.direction = wp.zeros((*shape, DIM), dtype=float)
        self.accel = wp.zeros((*shape, DIM), dtype=float)
        self.nefc = wp.zeros((n, len(TICKS)), dtype=int)
        self.rows = wp.zeros((*shape, 1280, len(COLUMNS)), dtype=float)
        self.jac = wp.zeros((n, len(TICKS), 1280, DIM), dtype=float)
        self.mass = wp.zeros((n, len(TICKS), DIM, DIM), dtype=float)

    def capture(self, s, original):
        m, d, system = s.m, s.d, s.component_solve
        if (
            len(STAGES) != d.nworld
            or m.nv != DIM
            or m.opt.iterations != LIMIT
            or d.njmax > 1280
            or m.nmaxcondim != 3
            or s.directions is None
            or not s.settings.symbolic
            or s.settings.early_exit
        ):
            raise ValueError("unexpected C10 solver")
        factor = system.solve
        step = solver._solver_iteration
        scheduled = s.settings.scheduled
        strips = system.strips if scheduled else system.groups
        inside = False

        def solve(ctx):
            args = [s.tick, d.solver_niter, ctx.done]
            e = d.efc
            wp.launch(
                _rows,
                dim=(d.nworld, d.njmax),
                inputs=[
                    *args,
                    inside,
                    d.nefc,
                    e.type,
                    e.state,
                    e.D,
                    ctx.Jaref,
                    e.force,
                    e.aref,
                    e.frictionloss,
                    e.id,
                    d.contact.friction,
                    m.opt.impratio_invsqrt,
                    d.contact.efc_address,
                    e.J_rownnz,
                    e.J_rowadr,
                    e.J_colind,
                    e.J,
                    self.nefc,
                    self.rows,
                    self.jac,
                ],
            )
            wp.launch(
                _before,
                dim=(d.nworld, DIM, 32),
                inputs=[
                    *args,
                    d.efc.Ma,
                    d.qfrc_smooth,
                    d.qfrc_constraint,
                    ctx.grad,
                    ctx.h,
                    system.tree,
                    strips,
                    scheduled,
                    inside,
                    self.factored,
                    self.captured,
                    self.upper,
                    self.rhs,
                    m.M_elemid,
                    d.M,
                    d.qacc,
                    self.mass,
                    self.accel,
                ],
            )
            factor(ctx)
            wp.launch(
                _after,
                dim=(d.nworld, DIM),
                inputs=[*args, ctx.search, inside, self.direction],
            )

        def iteration(m, d, ctx, nsolving, compact=False):
            nonlocal inside
            if m is not s.m or d is not s.d:
                return step(m, d, ctx, nsolving, compact=compact)
            wp.copy(self.previous, ctx.done)
            self.factored.zero_()
            inside = True
            step(m, d, ctx, nsolving, compact=compact)
            inside = False
            wp.launch(
                _decision,
                dim=d.nworld,
                inputs=[
                    s.tick,
                    d.solver_niter,
                    self.previous,
                    ctx.done,
                    ctx.inertia_scale,
                    m.opt.tolerance,
                    ctx.alpha,
                    ctx.improvement,
                    ctx.grad_dot,
                    ctx.newton_decrement,
                    s.directions.mask,
                    self.factored,
                    d.efc.Ma,
                    d.qfrc_smooth,
                    d.qfrc_constraint,
                    ctx.search,
                    self.gates,
                    self.bad,
                ],
            )

        with (
            patch.object(system, "solve", solve),
            patch.object(solver, "_solver_iteration", iteration),
        ):
            original(s)

    @contextmanager
    def instrument(self):
        with LOCK:
            original = Stepper._capture
            with patch.object(Stepper, "_capture", lambda s: self.capture(s, original)):
                yield

    def read(self, s):
        np.testing.assert_array_equal(self.bad.numpy(), 0)
        counts = self.captured.numpy()
        if not np.isin(counts, [0, 1]).all():
            raise ValueError("reused linear sample slot")
        w, slots = np.nonzero(counts)
        systems = np.column_stack((w, np.array(TICKS)[slots // SLOTS], slots % SLOTS))
        gates = self.gates.numpy()
        stats = s.tape.stats.numpy()
        niter = stats[:, :, 2]
        np.testing.assert_array_equal(stats[:, :, (0, 5)], 0)
        np.testing.assert_array_equal(
            s.directions.counts.numpy(),
            np.column_stack((niter.sum(axis=1), gates[..., 6].sum(axis=(1, 2)))),
        )
        nefc = self.nefc.numpy().ravel()
        n = nefc.max()
        return {
            "niter": niter,
            "gates": gates,
            "systems": systems.astype(np.int32),
            "upper": self.upper.numpy()[w, slots][:, *np.triu_indices(DIM)],
            "rhs": self.rhs.numpy()[w, slots],
            "direction": self.direction.numpy()[w, slots],
            "acceleration": self.accel.numpy()[w, slots],
            "nefc": nefc,
            "rows": self.rows.numpy()[w, slots, :n],
            "jac": self.jac.numpy().reshape(len(nefc), 1280, DIM)[:, :n],
            "mass": self.mass.numpy().reshape(len(nefc), DIM, DIM)[
                :, *np.triu_indices(DIM)
            ],
        }


def run(preset, device, path):
    require_cuda(device)
    starts, commands = inputs()
    with wp.ScopedDevice(device):
        probe = Probe()
        with probe.instrument():
            batch = Batch(
                len(STAGES),
                stage=STAGES,
                settings=preset,
                device=device,
                evaluator="verify",
            )
        with batch as b:
            b.reset()
            if [sha256(p.state.tobytes()).hexdigest() for p in b.starts] != starts:
                raise ValueError("mismatched reset")
            obs, r, end, timeout, infos = b.step(commands)
            if (
                not np.isfinite(obs).all()
                or not np.isfinite(r).all()
                or end.any()
                or timeout.any()
                or any(
                    not i["integrity"] or i["gpu_flags"] or i["recorder_flags"]
                    for i in infos
                )
            ):
                raise ValueError("invalid physical interval")
            samples = probe.read(b.engine)
            structure = check_structure(b.engine)
    metrics = audit(samples)
    file = path.with_suffix(".npz")
    path.parent.mkdir(parents=True, exist_ok=True)
    with file.open("xb") as f:
        np.savez_compressed(f, **samples)
    write(
        path,
        {
            "preset": preset,
            "versions": versions(),
            "stages": list(STAGES),
            "starts": starts,
            "commands": sha256(commands.tobytes()).hexdigest(),
            "fields": list(DECISIONS),
            "row_fields": list(COLUMNS),
            "ticks": list(TICKS),
            "boundary_structure": structure,
            "samples_sha256": digest(file),
            "metrics": metrics,
        },
    )
    print(preset, metrics)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--preset",
        choices=sorted(
            {
                DEFAULT_PRESET,
                BATCH_PRESET,
                NATIVE_PRESET,
                "convex",
                "cohort64",
                "checked",
                "grouped",
                "sat",
                "sat64",
                "sat_grouped",
                "sat_axis",
                "sat_axis64",
                "sat_axis_grouped",
                "sat_bidir",
                "sat_bidir64",
                "sat_bidir_grouped",
            }
        ),
        default=DEFAULT_PRESET,
    )
    cli.add_argument("--device", default="cuda:0")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if (
        args.out.suffix != ".json"
        or args.out.exists()
        or args.out.with_suffix(".npz").exists()
    ):
        cli.error("use a new .json path and unused .npz sibling")
    wp.config.log_level = wp.LOG_WARNING
    run(args.preset, args.device, args.out)
