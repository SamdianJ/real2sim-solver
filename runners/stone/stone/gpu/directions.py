"""Avoid computing a direction that 4.1 will not use on the next iteration.

MJWarp 4.1 calls its direction solve once in initialization and once after
each linesearch. After a linesearch the first three native convergence tests
depend only on values already available *before* factorization. The fourth
test requires the Newton decrement. A world that fails the first three must
still run the full factorization and the decrement test.

An optional earlier gate uses just alpha and improvement. When either
already implies convergence, the next gradient and Hessian are also
unnecessary. Never check a stale gradient to decide to skip a solve.

This code never writes the engine's done bits, iteration counts, reported
forces, velocity, acceleration, tolerance or objective. The unmodified 4.1
_solve_done kernel runs in all cases, including for the last iteration.
"""

from contextlib import contextmanager
from copy import copy
from unittest.mock import patch

import warp as wp
from mujoco_warp._src import solver, types

from .components import LOCK


@wp.kernel(enable_backward=False)
def _needed(
    done: wp.array[bool],
    tol: wp.array[float],
    scale: wp.array[float],
    dot: wp.array[float],
    change: wp.array[float],
    alpha: wp.array[float],
    mask: wp.array[bool],
    any_live: wp.array[int],
    counts: wp.array2d[int],
    before_gradient: bool,
):
    w = wp.tid()
    if done[w]:
        mask[w] = True
        return
    limit = tol[w % tol.shape[0]]
    reduction = scale[w] * change[w]
    final = alpha[w] == 0.0 or (reduction > 0.0 and reduction < limit)
    if not before_gradient:
        final = final or scale[w] * wp.sqrt(dot[w]) < limit
    mask[w] = final
    counts[w, 0] += 1
    if final:
        counts[w, 1] += 1
    else:
        wp.atomic_or(any_live, 0, 1)


@wp.kernel(enable_backward=False)
def _check(mask: wp.array[bool], done: wp.array[bool], errors: wp.array[int]):
    w = wp.tid()
    if mask[w] and not done[w]:
        wp.atomic_or(errors, w, 4)


class Directions:
    def __init__(self, m, d, errors, *, before_gradient=False):
        if (
            not m.opt.graph_conditional
            or m.opt.solver != types.SolverType.NEWTON
            or solver._use_incremental(m)
            or m.opt.integrator != types.IntegratorType.IMPLICITFAST
        ):
            raise ValueError("requires the 4.1 full elliptic Newton path")
        self.mask = wp.empty(d.nworld, dtype=bool)
        self.live = wp.empty(1, dtype=int)
        self.counts = wp.zeros((d.nworld, 2), dtype=int)
        self.errors = errors
        self.before_gradient = before_gradient
        self.m, self.d = m, d

    @contextmanager
    def capture(self):
        m, d = self.m, self.d
        with LOCK:
            native = solver._solver_iteration
            name = (
                "_update_gradient"
                if self.before_gradient
                else "_cholesky_factorize_solve"
            )
            direction = getattr(solver, name)
            hits = 0

            def maybe_solve(model, data, ctx, *args, **kwargs):
                nonlocal hits
                if model is not m or data is not d:
                    return direction(model, data, ctx, *args, **kwargs)
                hits += 1
                self.live.zero_()
                wp.launch(
                    _needed,
                    dim=d.nworld,
                    inputs=[
                        ctx.done,
                        m.opt.tolerance,
                        ctx.inertia_scale,
                        ctx.grad_dot,
                        ctx.improvement,
                        ctx.alpha,
                        self.mask,
                        self.live,
                        self.counts,
                        self.before_gradient,
                    ],
                )
                # Only the guarded branch sees the extra skip bits.
                # Native convergence continues to use the real ctx.done.
                local = copy(ctx)
                local.done = self.mask

                wp.capture_if(
                    self.live, lambda: direction(m, d, local, *args, **kwargs)
                )

            def iteration(m, d, ctx, nsolving, compact=False):
                if m is not self.m or d is not self.d:
                    return native(m, d, ctx, nsolving, compact=compact)
                if compact:
                    raise RuntimeError("compact solve cannot reuse the full-data gate")
                before = hits
                with patch.object(solver, name, maybe_solve):
                    native(m, d, ctx, nsolving, compact=False)
                if hits != before + 1:
                    raise RuntimeError("unexpected direction dispatch")
                wp.launch(
                    _check, dim=d.nworld, inputs=[self.mask, ctx.done, self.errors]
                )

            with patch.object(solver, "_solver_iteration", iteration):
                yield
            if not hits:
                raise RuntimeError("missing iterative Newton solve")
