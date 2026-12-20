"""Precompute relative DOF support for Stone's 3D elliptic contact rows.

One warp owns each contact. The two kinematic paths are constant, while the
contact set, lever arms, frames, velocities and coefficients remain live.
Only dispatch during graph construction for a matching model and data.
"""

from contextlib import contextmanager
from unittest.mock import patch

import numpy as np
import warp as wp
from mujoco_warp._src import constraint, types

from .components import LOCK


def ancestry(src):
    # Kinematic ancestors of a welded body equal those of its moving parent.
    mask = np.zeros((src.nbody, src.nv), bool)
    mask[src.dof_bodyid, np.arange(src.nv)] = True
    for b in range(1, src.nbody):
        mask[b] |= mask[src.body_parentid[b]]
    np.testing.assert_array_equal(mask, mask[src.body_weldid])
    return mask


def paths(src):
    mask = ancestry(src)
    # A common ancestor contributes equal velocities at the same point.
    left, right, col = np.nonzero((mask[:, None, :] ^ mask[None, :, :])[:, :, ::-1])
    dof = src.nv - 1 - col
    key = left * src.nbody + right
    counts = np.bincount(key, minlength=src.nbody**2)
    if max(counts) > 31:
        raise ValueError("contact path exceeds a single warp")
    offsets = np.arange(len(key)) - (counts.cumsum() - counts)[key]
    table = np.zeros((len(counts), 32), np.int32)
    table[key, offsets] = np.where(mask[right, dof], dof + 1, -dof - 1)
    table[:, 31] = counts
    return table.reshape(src.nbody, src.nbody, 32)


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    for(int s=16;s;s>>=1) x+=__shfl_down_sync(0xffffffff,x,s);
#endif
    return x;
""")
def _sum32(x: float) -> float: ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _relative(
    columns: wp.array3d[int],
    body: wp.array[int],
    root: wp.array[int],
    active: wp.array[int],
    world: wp.array[int],
    dim: wp.array[int],
    geoms: wp.array[wp.vec2i],
    point: wp.array[wp.vec3],
    frame: wp.array[wp.mat33],
    adr: wp.array2d[int],
    nnz: wp.array2d[int],
    start: wp.array2d[int],
    com: wp.array2d[wp.vec3],
    motion: wp.array2d[wp.spatial_vector],
    speed: wp.array2d[float],
    ind: wp.array3d[int],
    jac: wp.array3d[float],
    vel: wp.array2d[float],
    fault: wp.array[int],
):
    tid = wp.tid()
    c = tid // 32
    lane = tid % 32
    if c >= active[0]:
        return
    r = adr[c, 0]
    if r < 0:
        return
    w = world[c]
    i = body[geoms[c][0]]
    j = body[geoms[c][1]]
    if (
        dim[c] != 3
        or r + 2 >= nnz.shape[1]
        or adr[c, 1] != r + 1
        or adr[c, 2] != r + 2
        or nnz[w, r] != columns[i, j, 31]
    ):
        if lane == 0:
            wp.atomic_or(fault, w, 2)
        return
    value = wp.vec3()
    if lane < nnz[w, r]:
        signed_column = columns[i, j, lane]
        index = wp.abs(signed_column) - 1
        side = wp.where(signed_column > 0, j, i)
        arm = point[c] - com[w, root[side]]
        axis = motion[w, index]
        delta = wp.spatial_bottom(axis) + wp.cross(wp.spatial_top(axis), arm)
        if signed_column < 0:
            delta = -delta
        projected = frame[c] @ delta
        for k in range(3):
            col = start[w, r + k] + lane
            ind[w, 0, col] = index
            jac[w, 0, col] = projected[k]
        value = projected * speed[w, index]
    for k in range(3):
        v = _sum32(value[k])
        if lane == 0:
            vel[w, r + k] = v


class Jacobian:
    def __init__(self, src, m, d, fault):
        if (
            m.nflex
            or m.nmaxcondim != 3
            or np.any(src.geom_condim != 3)
            or np.any(src.pair_dim != 3)
            or m.opt.deterministic
            or m.opt.cone != types.ConeType.ELLIPTIC
            or not m.is_sparse
        ):
            raise ValueError("unsupported contact layout")
        self.table = wp.array(paths(src), dtype=int, device=d.qpos.device)
        self.m = m
        self.d = d
        self.fault = fault
        self.calls = 0

    def launch(self, original):
        self.calls += 1
        m, d = self.m, self.d
        c, e = d.contact, d.efc
        return original(
            _relative,
            dim=d.naconmax * 32,
            block_dim=128,
            inputs=[
                self.table,
                m.geom_bodyid,
                m.body_rootid,
                d.nacon,
                c.worldid,
                c.dim,
                c.geom,
                c.pos,
                c.frame,
                c.efc_address,
                e.J_rownnz,
                e.J_rowadr,
                d.subtree_com,
                d.cdof,
                d.qvel,
                e.J_colind,
                e.J,
                e.Jqvel,
                self.fault,
            ],
        )

    @contextmanager
    def capture(self):
        with LOCK:
            before = self.calls
            original = wp.launch
            kernel = constraint._efc_contact_jac_sparse(self.m.opt.cone, 3, 0, False)

            def dispatch(*args, **kwargs):
                fn = args[0] if args else kwargs.get("kernel")
                inputs = kwargs.get("inputs", ())
                if fn is kernel and len(inputs) == 21 and inputs[6] is self.d.qvel:
                    return self.launch(original)
                return original(*args, **kwargs)

            with patch.object(wp, "launch", dispatch):
                yield
            if self.calls == before:
                raise RuntimeError("MJWarp contact dispatch changed")
