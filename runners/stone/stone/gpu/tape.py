"""CUDA contact evidence for the original 2 kHz Stone evaluator.

Never run CPU collision detection on a GPU state to infer GPU contacts.
Read the actual post-solve forces, pre-integration transforms and post-step
coordinates, including impulses shorter than a single control period.
"""

import numpy as np
import warp as wp

from .record import (
    NB,
    NE,
    NQ,
    NT,
    NV,
    STRIDE,
    WIDTH,
    E,
    FrameAudit,
    I,
    Q,
    R,
    T,
    X,
    contact_view,
    rotations,
)

__all__ = [
    "NB",
    "NE",
    "NQ",
    "NT",
    "NV",
    "STRIDE",
    "WIDTH",
    "E",
    "FrameAudit",
    "I",
    "Q",
    "R",
    "T",
    "Tape",
    "X",
    "contact_view",
    "rotations",
]


@wp.kernel(enable_backward=False)
def _status(
    slot: wp.array[int],
    ne: wp.array[int],
    nefc: wp.array[int],
    it: wp.array[int],
    flags: wp.array[int],
    nacon: wp.array[int],
    total: int,
    stats: wp.array3d[int],
):
    w = wp.tid()
    s = slot[0]
    stats[w, s, 0] = flags[w]
    stats[w, s, 1] = nefc[w]
    stats[w, s, 2] = it[w]
    stats[w, s, 3] = ne[w]
    stats[w, s, 4] = 0
    stats[w, s, 5] = int(nacon[0] > total)


@wp.kernel(enable_backward=False)
def _state(
    slot: wp.array[int],
    q: wp.array2d[float],
    v: wp.array2d[float],
    ten: wp.array2d[float],
    pos: wp.array2d[wp.vec3],
    quat: wp.array2d[wp.quat],
    ids: wp.array2d[int],
    eq: wp.array2d[float],
    qf: wp.array2d[float],
    xf: wp.array2d[wp.spatial_vector],
    record: wp.array3d[float],
    stats: wp.array3d[int],
):
    w, k = wp.tid()
    s = slot[0]
    record[w, s, k] = q[w, k]
    if not wp.isfinite(q[w, k]):
        wp.atomic_or(stats, w, s, 5, 2)
    if k < NV:
        if not wp.isfinite(v[w, k]):
            wp.atomic_or(stats, w, s, 5, 2)
        if qf[w, k] != 0.0:
            wp.atomic_or(stats, w, s, 5, 4)
    if k < NT:
        record[w, s, T + k] = ten[w, k]
    if k < NB:
        for a in range(3):
            record[w, s, X + 3 * k + a] = pos[w, k][a]
        for b in range(4):
            record[w, s, R + 4 * k + b] = quat[w, k][b]
        for c in range(6):
            if xf[w, k][c] != 0.0:
                wp.atomic_or(stats, w, s, 5, 4)
    if k < NE:
        record[w, s, I + k] = float(ids[w, k])
        record[w, s, E + k] = eq[w, k]


@wp.kernel(enable_backward=False)
def _contacts(
    slot: wp.array[int],
    n: wp.array[int],
    worlds: wp.array[int],
    geoms: wp.array[wp.vec2i],
    ids: wp.array[int],
    dist: wp.array[float],
    dim: wp.array[int],
    frame: wp.array[wp.mat33],
    adr: wp.array2d[int],
    force: wp.array2d[float],
    stats: wp.array3d[int],
    out: wp.array4d[float],
):
    k = wp.tid()
    if k >= n[0]:
        return
    w = worlds[k]
    s = slot[0]
    j = wp.atomic_add(stats, w, s, 4, 1)
    if j >= out.shape[2] or dim[k] != 3:
        wp.atomic_or(stats, w, s, 5, 1)
        return
    a = adr[k, 0]
    if a >= 0 and a + 2 >= force.shape[1]:
        wp.atomic_or(stats, w, s, 5, 1)
        return
    out[w, s, j, 0] = float(ids[geoms[k][0]])
    out[w, s, j, 1] = float(ids[geoms[k][1]])
    out[w, s, j, 2] = dist[k]
    out[w, s, j, 3] = float(a)
    for i in range(3):
        f = 0.0
        if a >= 0:
            f = force[w, a + i]
        if not wp.isfinite(f) or not wp.isfinite(dist[k]):
            wp.atomic_or(stats, w, s, 5, 2)
        out[w, s, j, 4 + i] = f
        for b in range(3):
            out[w, s, j, 7 + 3 * i + b] = frame[k][i, b]


class Tape:
    def __init__(self, bridge, substeps, capacity):
        m, d = bridge.m, bridge.d
        if (m.nq, m.nv, m.nbody, m.ntendon) != (NQ, NV, NB, NT) or d.njmax < NE:
            raise ValueError("unexpected C10 model size")
        if list(bridge.solver.mj_model.eq_type) != [0, 0, 2, 0, 0, 2] + [0] * 12:
            raise ValueError("unexpected equality layout")
        self.ids = bridge.geom_ids
        self.rows = substeps + 1  # separate forward at the control boundary
        self.stats = wp.zeros((d.nworld, self.rows, 6), dtype=int)
        self.state = wp.empty((d.nworld, self.rows, STRIDE), dtype=float)
        self.contacts = wp.empty((d.nworld, self.rows, capacity, WIDTH), dtype=float)

    def capture(self, d, slot):
        c = d.contact
        wp.launch(
            _status,
            d.nworld,
            [
                slot,
                d.ne,
                d.nefc,
                d.solver_niter,
                d.overflow,
                d.nacon,
                d.naconmax,
                self.stats,
            ],
        )
        wp.launch(
            _state,
            (d.nworld, NQ),
            [
                slot,
                d.qpos,
                d.qvel,
                d.ten_length,
                d.xpos,
                d.xquat,
                d.efc.id,
                d.efc.pos,
                d.qfrc_applied,
                d.xfrc_applied,
                self.state,
                self.stats,
            ],
        )
        wp.launch(
            _contacts,
            d.naconmax,
            [
                slot,
                d.nacon,
                c.worldid,
                c.geom,
                self.ids,
                c.dist,
                c.dim,
                c.frame,
                c.efc_address,
                d.efc.force,
                self.stats,
                self.contacts,
            ],
        )

    def read(self):
        stats = self.stats.numpy()
        if np.any(stats[:, :, 5] & 1):
            raise RuntimeError(
                "contact capture overflow or unexpected contact dimension"
            )
        return stats, self.state.numpy(), self.contacts.numpy()
