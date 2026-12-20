"""Build the symbolic Schur plan once per *current* constraint Jacobian.

Within one Newton solve the multipliers and cone curvature change, but
the sparse row support does not. The union of the supports is a conservative
graph, even if some contributions cancel at the current iterate. Rebuild it
after every collision update, including the explicit boundary forward.
"""

from contextlib import contextmanager
from unittest.mock import patch

import numpy as np
import warp as wp
from mujoco_warp._src import solver, types

from .components import DIM, LOCK
from .schur import TileSolve, _rounds


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    __shared__ unsigned int edges[23];
    if(t<23) edges[t]=1u<<t;
    __syncthreads();
    // Native sparse JT*D*J uses the head row's column indices for the
    // whole elliptic or equality block. Include even inactive blocks.
    for(int b=t;b<count;b+=WP_TILE_BLOCK_DIM){
        int j=wp::index(first,b);
        int n=wp::index(width,j), k=wp::index(address,j);
        unsigned int mask=0;
        for(int i=0;i<n;++i)
            mask|=1u<<wp::index(tree,wp::index(col,k+i));
        if(__popc(mask)>1){
            for(unsigned int m=mask;m;m&=m-1)
                atomicOr(&edges[__ffs(m)-1],mask);
        }
    }
    __syncthreads();
    if(t<23) wp::index(rows,t)=edges[t];
    __syncthreads();
#endif
""")
def _links(
    count: int,
    first: wp.array[int],
    width: wp.array[int],
    address: wp.array[int],
    col: wp.array[int],
    tree: wp.array[int],
    rows: wp.array[int],
    t: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _structure(
    blocks: wp.array[int],
    first: wp.array2d[int],
    width: wp.array2d[int],
    address: wp.array2d[int],
    col: wp.array3d[int],
    tree: wp.array[int],
    rows: wp.array2d[int],
    plan: wp.array3d[int],
):
    w, t = wp.tid()
    _links(blocks[w], first[w], width[w], address[w], col[w, 0], tree, rows[w], t)
    if t < 32:
        _rounds(rows[w], plan[w], t, False)


class SymbolicSolve(TileSolve):
    def prepare(self, d):
        e = d.efc
        wp.launch_tiled(
            _structure,
            dim=d.nworld,
            block_dim=256,
            inputs=[
                e.jtdaj_nblock,
                e.jtdaj_adr,
                e.J_rownnz,
                e.J_rowadr,
                e.J_colind,
                self.tree,
                self.groups,
                self.plan,
            ],
        )

    def solve(self, ctx):
        if self.rhs.shape != ctx.grad.shape:
            raise RuntimeError("unknown gradient padding")
        wp.copy(self.rhs, ctx.grad)
        self.factor(ctx, ctx.h)

    @contextmanager
    def capture(self, m, d):
        if (
            m.opt.integrator != types.IntegratorType.IMPLICITFAST
            or m.opt.enableflags
            or m.opt.disableflags
            or m.opt.deterministic
            or m.nflex
            or m.nmaxcondim != 3
        ):
            raise ValueError("requires the native 4.1 C10 elliptic Jacobian")
        # M is block-diagonal by tree. DOF friction only adds diagonal terms.
        tree = self.tree.numpy()
        r, c = np.nonzero(m.M_elemid.numpy()[:DIM, :DIM] >= 0)
        np.testing.assert_array_equal(tree[r], tree[c])
        self.rhs = wp.empty((d.nworld, m.nv_pad), dtype=float)
        with LOCK, super().capture(m, d):
            original = solver._solve
            prepared = 0

            def solve(model, data, ctx, compact=False):
                nonlocal prepared
                if model is m and data is d:
                    if compact:
                        raise RuntimeError("cannot reuse a plan on compacted worlds")
                    self.prepare(data)
                    prepared += 1
                return original(model, data, ctx, compact=compact)

            with patch.object(solver, "_solve", solve):
                yield
            if prepared < 2:
                raise RuntimeError("missing preparation on integration or observation")
