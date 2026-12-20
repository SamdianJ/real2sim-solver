"""Measure the native and checked EPA witnesses in identical local coordinates.

No dynamics or rewards run here. This reproduces the zero-margin, origin-
shifted mesh branch in MJWarp 4.1 and records data *before* clipping. Use
verify_depth for the complete clipped contact rows in the original scene.
"""

from functools import cache

import numpy as np

# ruff: noqa: SIM102  (Warp static branches must disappear at compile time)
import warp as wp
from mujoco_warp._src import collision_core, collision_gjk, types

from .mesh_depth import _contradiction, _separation, solver

MESH = wp.constant(int(types.GeomType.MESH))
FIELDS = (
    "geom_dataid",
    "geom_size",
    "mesh_vertadr",
    "mesh_vertnum",
    "mesh_graphadr",
    "mesh_vert",
    "mesh_graph",
    "mesh_polynum",
    "mesh_polyadr",
    "mesh_polynormal",
    "mesh_polyvertadr",
    "mesh_polyvertnum",
    "mesh_polyvert",
    "mesh_polymapadr",
    "mesh_polymapnum",
    "mesh_polymap",
)


@cache
def _probe(precise, full_sat, bidirectional=False):
    solve = solver(precise, full_sat, bidirectional)

    @wp.kernel(enable_backward=False, module="unique")
    def compare(
        steps: int,
        tol: float,
        pairs: wp.array[wp.vec2i],
        dataid: wp.array2d[int],
        size: wp.array2d[wp.vec3],
        vertadr: wp.array[int],
        num: wp.array[int],
        graphadr: wp.array[int],
        verts: wp.array[wp.vec3],
        graph: wp.array[int],
        npc: wp.array[int],
        pa: wp.array[int],
        norm: wp.array[wp.vec3],
        pva: wp.array[int],
        pvn: wp.array[int],
        pv: wp.array[int],
        pma: wp.array[int],
        pmn: wp.array[int],
        pm: wp.array[int],
        pos: wp.array2d[wp.vec3],
        quat: wp.array2d[wp.quat],
        v: wp.array2d[wp.vec3],
        vi: wp.array2d[int],
        fa: wp.array2d[int],
        pr: wp.array2d[wp.vec3],
        f2: wp.array2d[float],
        horizon: wp.array2d[int],
        flags: wp.array[int],
        out: wp.array2d[float],
    ):
        i = wp.tid()
        a, b = collision_core.geom_collision_pair_from_types(
            dataid,
            size,
            vertadr,
            num,
            graphadr,
            verts,
            graph,
            npc,
            pa,
            norm,
            pva,
            pvn,
            pv,
            pma,
            pmn,
            pm,
            pos,
            quat,
            MESH,
            MESH,
            pairs[i],
            i,
        )
        b.pos = b.pos - a.pos
        a.pos = wp.vec3()
        needs, _dist, _count, _p, _q, result, u, w = collision_gjk.gjk_phase(
            tol, 0.0, steps, a, b, MESH, MESH, a.pos, b.pos
        )
        if not needs:
            return
        depth, count, x, y, face = collision_gjk.epa_phase(
            tol,
            steps,
            result,
            u,
            w,
            MESH,
            MESH,
            v[i],
            vi[i],
            fa[i],
            pr[i],
            f2[i],
            horizon[i],
            False,
            i,
            flags,
        )
        out[i, 0] = depth
        if depth >= -128.0 * tol or count != 1 or face < 0:
            return
        if wp.static(not full_sat):
            if not _contradiction(u, w, x - y, depth, tol):
                return
        gap, axis = _separation(u, w)
        new, number, p, q, index = solve(
            tol,
            steps,
            result,
            u,
            w,
            MESH,
            MESH,
            v[i],
            vi[i],
            fa[i],
            pr[i],
            f2[i],
            horizon[i],
            False,
            i,
            flags,
        )
        if wp.static(full_sat):
            if wp.abs(gap - depth) <= 4.0 * tol:
                if new != depth or number != count or index != face:
                    wp.atomic_or(flags, i, 1)
                for j in range(3):
                    if p[j] != x[j] or q[j] != y[j]:
                        wp.atomic_or(flags, i, 1)
                return
        out[i, 1] = 1.0
        out[i, 2] = gap
        out[i, 3] = new
        out[i, 4] = float(index)
        out[i, 5] = float(number)
        for j in range(3):
            out[i, 6 + j] = axis[j]
            out[i, 9 + j] = p[j]
            out[i, 12 + j] = q[j]
            out[i, 15 + j] = b.pos[j]
            for k in range(3):
                out[i, 18 + 3 * j + k] = a.rot[j, k]
                out[i, 27 + 3 * j + k] = b.rot[j, k]

    return compare


def probe(
    m, model, pairs, positions, quats, precise, full_sat=False, bidirectional=False
):
    n, iterations = len(pairs), m.opt.ccd_iterations
    nv, nf = 10 + 2 * iterations, 6 + int(types.MJ_MAX_EPAFACES) * iterations
    buffers = [
        wp.empty((n, size), dtype=dtype)
        for size, dtype in (
            (nv, wp.vec3),
            (nv, int),
            (nf, int),
            (nf, wp.vec3),
            (nf, float),
            (int(types.MJ_MAX_EPAHORIZON), int),
        )
    ]
    out = wp.zeros((n, 36), dtype=float)
    flags = wp.zeros(n * 3, dtype=int)
    wp.launch(
        _probe(precise, full_sat, bidirectional),
        n,
        [
            iterations,
            float(m.opt.ccd_tolerance),
            wp.array(pairs, dtype=wp.vec2i),
            *(getattr(model, k) for k in FIELDS),
            wp.array(positions, dtype=wp.vec3),
            wp.array(quats, dtype=wp.quat),
            *buffers,
            flags,
            out,
        ],
    )
    return out.numpy().copy(), np.reshape(flags.numpy(), (3, n)).T.copy()
