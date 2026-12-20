"""Independent dense solves for the C10 CUDA component implementation."""

from types import SimpleNamespace

import numpy as np
import warp as wp

from ..config import Task
from ..env import PackingEnv
from .components import ComponentSolve
from .schedule import OneWorker, ScheduledSolve
from .schur import CoreSolve, InplaceSolve, PanelSolve, SchurSolve, TileSolve
from .symbolic import SymbolicSolve

SOLVERS = (
    ComponentSolve,
    SchurSolve,
    CoreSolve,
    InplaceSolve,
    PanelSolve,
    TileSolve,
    SymbolicSolve,
    ScheduledSolve,
    OneWorker,
)


def prepare_symbolic(solve, model, matrices):
    """Encode the dense test's tree couplings as sparse constraint supports."""
    n, trees = len(matrices), model.ntree
    body = model.dof_treeid
    i, j = np.triu_indices(trees, 1)
    columns = np.stack([model.tree_dofadr[i], model.tree_dofadr[j]], axis=-1)
    supports = np.zeros((n, len(i), 2), dtype=np.int32)
    counts = np.zeros(n, dtype=np.int32)
    for w, matrix in enumerate(matrices):
        live = np.zeros((trees, trees), bool)
        u, v = np.nonzero(matrix)
        live[body[u], body[v]] = True
        if w == 4:
            # Allow structurally possible edges that currently have zero curvature.
            live[1, 2:] = True
        blocks = columns[live[i, j]]
        supports[w, : len(blocks)] = blocks
        counts[w] = len(blocks)
    seq = np.tile(np.arange(len(i), dtype=np.int32), (n, 1))
    efc = SimpleNamespace(
        jtdaj_nblock=wp.array(counts),
        jtdaj_adr=wp.array(seq),
        J_rownnz=wp.array(np.full_like(seq, 2)),
        J_rowadr=wp.array(2 * seq),
        J_colind=wp.array(supports.reshape(n, 1, -1)),
    )
    solve.prepare(SimpleNamespace(nworld=n, efc=efc))


def verify(device="cuda:0", implementation=ComponentSolve):
    with wp.ScopedDevice(device), PackingEnv(Task.gusset()) as env:
        model = env.model
        rng = np.random.default_rng(17)
        nv = model.nv
        w = 10
        A = np.eye(nv)[None] * rng.uniform(1, 2, (w, nv))[:, None, :]

        def couple(i, indices):
            indices = np.asarray(indices)
            r = rng.normal(0, 0.35, (len(indices), len(indices)))
            A[i][np.ix_(indices, indices)] += r.T @ r

        for i in range(w):
            for tree in range(model.ntree):
                couple(i, np.flatnonzero(model.dof_treeid == tree))
        # Independent trees, coupled hands, a chain, a 140-DOF group,
        # irregular contacts, fully dense, plus an already-converged world.
        couple(1, [0, 21])
        for i in range(2, 12):
            couple(2, np.flatnonzero(np.isin(model.dof_treeid, [i, i + 1])))
        couple(3, np.arange(28, 168))
        for _ in range(12):
            couple(4, rng.choice(nv, size=7, replace=False))
        couple(5, np.arange(nv))
        # The last ten-DOF front touches both wrists and the tray (68
        # neighbour DOFs), then a one-neighbour and a two-neighbour case.
        for i, stop in enumerate((68, 40, 54), start=6):
            couple(i, np.r_[28:68, 0 : stop - 40, 258:268])
        A = A.astype(np.float32)
        g = rng.normal(size=(w, nv)).astype(np.float32)
        padded = np.full((w, nv + 4, nv + 4), np.nan, np.float32)
        i, j = np.triu_indices(nv)
        padded[:, i, j] = A[:, i, j]
        ctx = SimpleNamespace(
            h=wp.array(padded),
            grad=wp.array(g),
            done=wp.array(np.arange(w) == w - 1, dtype=bool),
            search=wp.zeros((w, nv), dtype=float),
            search_dot=wp.zeros(w, dtype=float),
            newton_decrement=wp.zeros(w, dtype=float),
        )
        solve = implementation(model, w)
        if isinstance(solve, SymbolicSolve):
            prepare_symbolic(solve, model, A)
        if isinstance(solve, ScheduledSolve):
            # Fill every cell outside the computed read set with NaN. A
            # dropped edge with nonzero A fails before any numeric solve.
            strips = solve.strips.numpy()
            t = model.dof_treeid
            read = (strips[:, t[i]] & (1 << t[j])) != 0
            read |= t[i] == t[j]
            assert not np.any(A[:, i, j][~read])
            padded[:, i, j] = np.where(read, A[:, i, j], np.nan)
            ctx.h.assign(padded)
        solve.solve(ctx)
        assert not solve.fault.numpy().any()
        x = ctx.search.numpy().astype(np.float64)
        exact = np.linalg.solve(A.astype(np.float64), -g[..., None].astype(np.float64))[
            ..., 0
        ]
        exact[-1] = 0
        np.testing.assert_allclose(x, exact, atol=1e-5, rtol=1e-4)
        np.testing.assert_allclose(
            ctx.search_dot.numpy(), (x * x).sum(axis=1), rtol=2e-5
        )
        np.testing.assert_allclose(
            ctx.newton_decrement.numpy(), -(x * g).sum(axis=1), rtol=2e-5
        )
        np.testing.assert_array_equal(x[-1], 0)
        groups = np.count_nonzero(solve.groups.numpy(), axis=1)
        if implementation is ComponentSolve:
            np.testing.assert_array_equal(groups[[0, 1, 2, 3, 5]], [23, 22, 13, 13, 1])
        else:
            np.testing.assert_array_equal(groups[[0, 1, 5]], [3, 2, 1])
        residual = np.linalg.norm(
            (A @ x[..., None])[..., 0] + g, axis=1
        ) / np.linalg.norm(g, axis=1)
        return {
            "groups": groups.tolist(),
            "relative_residual": residual[:-1].tolist(),
            "max_error": float(abs(x - exact).max()),
        }


if __name__ == "__main__":
    import json

    print(json.dumps({cls.__name__: verify(implementation=cls) for cls in SOLVERS}))
