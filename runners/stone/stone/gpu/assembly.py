"""C10 scheduling for sparse Newton assembly with few parallel worlds.

MJWarp still creates the active rows, computes the contact cone states and
accumulates their full Hessian. Spread each world's generalized-force scatter
over many blocks instead of scanning all its active columns inside one block.
The inertia scatter uses a map of static indices only. It reads actual M,
joint friction state and regularizer data on every Newton iteration.
"""

from contextlib import contextmanager
from unittest.mock import patch

import numpy as np
import warp as wp
from mujoco_warp._src import solver, types

from .components import DIM, LOCK

QUADRATIC = int(types.ConstraintState.QUADRATIC)
WIDTH = 16


@wp.kernel(enable_backward=False)
def _scatter(
    start: wp.array2d[int],
    rows: wp.array2d[int],
    live: wp.array[int],
    nnz: wp.array2d[int],
    address: wp.array2d[int],
    col: wp.array3d[int],
    jac: wp.array3d[float],
    forces: wp.array2d[float],
    changed: wp.array[int],
    done: wp.array[bool],
    out: wp.array2d[float],
):
    w, b, lane = wp.tid()
    if done[w] or b >= live[w] or not changed[w]:
        return
    # The rows of a block have the same support and adjacent storage.
    # The four individual DOF friction rows have already been handled by
    # the upstream initializer. They are absent from this block list.
    j = start[w, b]
    width = nnz[w, j]
    base = address[w, j]
    for k in range(lane, width, WIDTH):
        s = float(0.0)  # noqa: UP018 -- mutable accumulator in Warp
        for u in range(rows[w, b]):
            s += jac[w, 0, base + k + u * width] * forces[w, j + u]
        if s != 0.0:
            wp.atomic_add(out, w, col[w, 0, base + k], s)


@wp.kernel(enable_backward=False)
def _inertia(
    indices: wp.array[wp.vec3i],
    mass: wp.array2d[float],
    nf: wp.array[int],
    friction: wp.array2d[int],
    state: wp.array2d[int],
    regularizer: wp.array2d[float],
    done: wp.array[bool],
    h: wp.array3d[float],
):
    w, k = wp.tid()
    if done[w]:
        return
    item = indices[k]
    i, j, addr = item[0], item[1], item[2]
    if i >= DIM:
        h[w, i, i] = 1.0
        return
    entry = mass[w, addr]
    if i == j and nf[w] > 0:
        row = friction[w, i]
        if row >= 0 and state[w, row] == QUADRATIC:
            entry += regularizer[w, row]
    h[w, i, j] = entry


class Assembly:
    def __init__(self, m, d):
        if (
            not m.is_sparse
            or m.opt.solver != types.SolverType.NEWTON
            or m.opt.cone != types.ConeType.ELLIPTIC
            or m.opt.integrator != types.IntegratorType.IMPLICITFAST
            or m.opt.deterministic
            or m.opt.enableflags
            or m.nv != DIM
        ):
            raise ValueError("expected the C10 sparse elliptic assembly path")
        self.m, self.d = m, d
        index = m.M_elemid.numpy()[:DIM, :DIM].T
        row, col = np.nonzero(np.triu(index >= 0))
        entries = np.column_stack([row, col, index[row, col]])
        np.testing.assert_array_equal(np.sort(entries[:, 2]), np.arange(d.M.shape[1]))
        np.testing.assert_array_equal(row[row == col], np.arange(DIM))
        padding = np.arange(DIM, m.nv_pad)
        entries = np.vstack((entries, np.column_stack([padding, padding, padding])))
        self.indices = wp.array(entries.astype(np.int32), dtype=wp.vec3i)
        self.scatters = self.inertias = 0

    def scatter(self, ctx, changed):
        d = self.d
        e = d.efc
        wp.launch(
            _scatter,
            dim=(d.nworld, d.njmax, WIDTH),
            block_dim=128,
            inputs=[
                e.jtdaj_adr,
                e.jtdaj_nrow,
                e.jtdaj_nblock,
                e.J_rownnz,
                e.J_rowadr,
                e.J_colind,
                e.J,
                e.force,
                changed,
                ctx.done,
                d.qfrc_constraint,
            ],
        )
        self.scatters += 1

    def initialize(self, done, h, launch=wp.launch):
        d = self.d
        if h.shape != (d.nworld, self.m.nv_pad, self.m.nv_pad):
            raise ValueError("unexpected Newton scratch size")
        # H is an iteration-local workspace. After convergence no part of
        # the solver reads it again for that world.
        h.zero_()
        launch(
            _inertia,
            dim=(d.nworld, self.indices.shape[0]),
            inputs=[
                self.indices,
                d.M,
                d.nf,
                d.dof_frictionadr,
                d.efc.state,
                d.efc.D,
                done,
                h,
            ],
        )
        self.inertias += 1

    @contextmanager
    def capture(self):
        with LOCK:
            qfrc = solver._update_qfrc_constraint_blocks
            kernel = solver._update_gradient_init_h_sparse(False)
            launch = wp.launch
            before = self.scatters, self.inertias

            def scatter(m, d, ctx, changed):
                if m is self.m and d is self.d:
                    return self.scatter(ctx, changed)
                return qfrc(m, d, ctx, changed)

            def dispatch(*args, **kwargs):
                operation = args[0] if args else kwargs.get("kernel")
                inputs = kwargs.get("inputs", ())
                if operation is kernel and len(inputs) == 9 and inputs[3] is self.d.M:
                    return self.initialize(inputs[-1], kwargs["outputs"][0], launch)
                return launch(*args, **kwargs)

            with (
                patch.object(solver, "_update_qfrc_constraint_blocks", scatter),
                patch.object(wp, "launch", dispatch),
            ):
                yield
            if before[0] == self.scatters or before[1] == self.inertias:
                raise RuntimeError("no C10 sparse assembly intercepted")
