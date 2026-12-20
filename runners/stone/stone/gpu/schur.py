"""Parallel elimination of independent 10-DOF nodes before the central solve.

The sparsity pattern is read from the actual Hessian every time. Only nodes
with <=3 neighbours are condensed, including their complete Schur update.
No contact or coupling is dropped. Remaining components of arbitrary size
use the same direct solve, including when there are no eligible nodes.
"""

import numpy as np
import warp as wp

from .components import DIM, TREES, ComponentSolve, _eliminate, _norms
from .panels import expand_panel, reduce_panel


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    __shared__ unsigned int links;
    if (!lane) links=1u<<item;
    __syncthreads();
    int first=wp::index(starts,item), last=wp::index(starts,item+1);
    unsigned int mask=0;
    for(int k=lane;k<(last-first)*268;k+=WP_TILE_BLOCK_DIM) {
        int i=first+k/268, j=k%268;
        float a=i<=j ? wp::index(h,i,j) : wp::index(h,j,i);
        if(a!=0.0f) mask|=1u<<wp::index(tree,j);
        if(i<=j) wp::index(work,i,j)=a;
        if(i==j) wp::index(rhs,i)=wp::index(g,i);
    }
    for(int k=16;k>0;k/=2) mask|=__shfl_down_sync(0xffffffff,mask,k);
    if(!(lane%32)) atomicOr(&links,mask);
    __syncthreads();
    if(!lane) wp::index(rows,item)=links;
#endif
""")
def _copy(
    h: wp.array2d[float],
    g: wp.array[float],
    starts: wp.array[int],
    tree: wp.array[int],
    work: wp.array2d[float],
    rhs: wp.array[float],
    rows: wp.array[int],
    item: int,
    lane: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _graph(
    done: wp.array[bool],
    h: wp.array3d[float],
    g: wp.array2d[float],
    starts: wp.array[int],
    tree: wp.array[int],
    work: wp.array3d[float],
    rhs: wp.array2d[float],
    rows: wp.array2d[int],
):
    w, item, lane = wp.tid()
    if not done[w]:
        _copy(h[w], g[w], starts, tree, work[w], rhs[w], rows[w], item, lane)


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    // The native elliptic solver rebuilds the upper triangle on every
    // iteration. Consume that workspace in place. Only cross-tree entries
    // can change the graph, and the reverse edge follows by symmetry.
    __shared__ unsigned int links;
    if (!lane) links=1u<<item;
    __syncthreads();
    int first=wp::index(starts,item), last=wp::index(starts,item+1);
    unsigned int mask=0;
    if (lane < last-first) wp::index(rhs,first+lane)=wp::index(g,first+lane);
    for (int i=first+lane/32;i<last;i+=WP_TILE_BLOCK_DIM/32) {
        for (int j=last+lane%32;j<268;j+=32) {
            if (wp::index(h,i,j)!=0.0f) mask |= 1u<<wp::index(tree,j);
        }
    }
    for (int k=16;k>0;k/=2) mask|=__shfl_down_sync(0xffffffff,mask,k);
    if(!(lane%32) && mask) atomicOr(&links,mask);
    __syncthreads();
    if(!lane) wp::index(rows,item)=links;
#endif
""")
def _upper(
    h: wp.array2d[float],
    g: wp.array[float],
    starts: wp.array[int],
    tree: wp.array[int],
    rhs: wp.array[float],
    rows: wp.array[int],
    item: int,
    lane: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _edges(
    done: wp.array[bool],
    h: wp.array3d[float],
    g: wp.array2d[float],
    starts: wp.array[int],
    tree: wp.array[int],
    rhs: wp.array2d[float],
    rows: wp.array2d[int],
):
    w, item, lane = wp.tid()
    if not done[w]:
        _upper(h[w], g[w], starts, tree, rhs[w], rows[w], item, lane)


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    unsigned int row=lane<23?wp::index(rows,lane):0;
    if (upper) {
        for (int i=0;i<23;++i)
            if (__shfl_sync(0xffffffff,row,i) & (1u<<lane)) row |= 1u<<i;
    }
    int phase=-1,support=0;
    for (int round=0;round<3;++round) {
        unsigned int picked=0;
        // Every lane makes the same greedy selection, from outer nodes inward.
        for(int i=22;i>=3;--i) {
            unsigned int adj=__shfl_sync(0xffffffff,row,i);
            if(adj && !(adj & picked) && __popc(adj)<=4) picked |= 1u<<i;
        }
        unsigned int next=row;
        for(int i=3;i<23;++i) {
            unsigned int adj=__shfl_sync(0xffffffff,row,i);
            if((picked & row) & (1u<<i)) next|=adj;
        }
        if(picked&(1u<<lane)) {
            phase=round; support=row & ~picked; row=0;
        } else row=next & ~picked;
    }
    for(int i=0;i<23;++i) {
        unsigned int reach=__shfl_sync(0xffffffff,row,i);
        if(row & (1u<<i)) row|=reach;
    }
    if(lane<23) {
        wp::index(plan,lane,0)=phase;
        wp::index(plan,lane,1)=support;
        wp::index(rows,lane)=(__ffs(row)-1==lane)?row:0;
    }
#endif
""")
def _rounds(rows: wp.array[int], plan: wp.array2d[int], lane: int, upper: bool): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _plan(
    done: wp.array[bool], rows: wp.array2d[int], plan: wp.array3d[int], upper: bool
):
    w, lane = wp.tid()
    if not done[w]:
        _rounds(rows[w], plan[w], lane, upper)


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    // Largest exterior is 40 + 14 + 14. Add ten pivots and the rhs.
    __shared__ float m[10][81];
    __shared__ int id[80],n;
    if(lane<10) id[lane]=68+10*node+lane;
    if(lane<32) {
        int count=10;
        for (int base=0;base<268;base+=32) {
            int j=base+lane;
            bool live=j<268 && (support & (1u<<wp::index(tree,j)));
            unsigned int valid=__ballot_sync(0xffffffff,live);
            if(live) id[count+__popc(valid & ((1u<<lane)-1))]=j;
            count+=__popc(valid);
        }
        if(!lane) { n=count; wp::index(index,0)=count; }
    }
    __syncthreads();
    if(lane<n-10) wp::index(index,1+lane)=id[10+lane];
    for (int f=lane;f<10*(n+1);f+=WP_TILE_BLOCK_DIM) {
        int i=f/(n+1),j=f%(n+1);
        if(j<i) continue;
        int u=id[i];
        if(j==n) m[i][j]=wp::index(rhs,u);
        else {
            int v=id[j];
            m[i][j]=u<v?wp::index(a,u,v):wp::index(a,v,u);
        }
    }
    __syncthreads();
    // Cholesky of the diagonal block and forward solves for every exterior
    // column, including the load vector. Stage peers never share pivots.
    #pragma unroll 10
    for (int k=0;k<10;++k) {
        if(!lane) {
            float d=m[k][k];
            if(!(d>0.0f) || !isfinite(d)) atomicOr(&wp::index(fault,world),1);
            m[k][k]=rsqrtf(d);
        }
        __syncthreads();
        if(lane>k && lane<=n) m[k][lane]*=m[k][k];
        __syncthreads();
        for(int p=lane;p<(9-k)*(n+1);p+=WP_TILE_BLOCK_DIM) {
            int i=k+1+p/(n+1),j=p%(n+1);
            if(j>=i) m[i][j]=fmaf(-m[k][i],m[k][j],m[i][j]);
        }
        __syncthreads();
    }
    for (int f=lane;f<10*(n+1);f+=WP_TILE_BLOCK_DIM) {
        int i=f/(n+1),j=f%(n+1);
        if(j>=i) wp::index(factors,i,j)=m[i][j];
    }
    // Independent pivots can have common neighbours. Add all Schur blocks.
    int cols=n-10;
    for(int f=lane;f<cols*(cols+1)/2+cols;f+=WP_TILE_BLOCK_DIM) {
        int j=static_cast<int>(sqrtf(2.0f*f+0.25f)-0.5f);
        int i=f-j*(j+1)/2+10;
        j+=10;
        float v=0.0f;
        #pragma unroll 10
        for (int k=0;k<10;++k) v=fmaf(m[k][i],m[k][j],v);
        if(j==n) atomicAdd(&wp::index(rhs,id[i]),-v);
        else atomicAdd(&wp::index(a,id[i],id[j]),-v);
    }
#endif
""")
def _front(
    a: wp.array2d[float],
    rhs: wp.array[float],
    tree: wp.array[int],
    support: int,
    factors: wp.array2d[float],
    index: wp.array[int],
    fault: wp.array[int],
    world: int,
    node: int,
    lane: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _reduce(
    done: wp.array[bool],
    plan: wp.array3d[int],
    tree: wp.array[int],
    a: wp.array3d[float],
    rhs: wp.array2d[float],
    factors: wp.array4d[float],
    index: wp.array3d[int],
    fault: wp.array[int],
    phase: int,
):
    w, i, lane = wp.tid()
    if not done[w] and plan[w, i + 3, 0] == phase:
        _front(
            a[w],
            rhs[w],
            tree,
            plan[w, i + 3, 1],
            factors[w, i],
            index[w, i],
            fault,
            w,
            i,
            lane,
        )


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    __shared__ float b[10];
    int n=wp::index(index,0);
    for(int i=lane/32;i<10;i+=WP_TILE_BLOCK_DIM/32) {
        float s=0.0f;
        for (int j=10+lane%32;j<n;j+=32)
            s=fmaf(wp::index(factors,i,j),wp::index(search,wp::index(index,j-9)),s);
        for (int k=16;k>0;k/=2) s+=__shfl_down_sync(0xffffffff,s,k);
        if (!(lane%32)) b[i]=-s-wp::index(factors,i,n);
    }
    __syncthreads();
    if (lane<32) {
        float y=lane<10?b[lane]:0.0f;
        #pragma unroll 10
        for(int i=9;i>=0;--i) {
            if(lane==i) y*=wp::index(factors,i,i);
            float x=__shfl_sync(0xffffffff,y,i);
            if(lane<i) y=fmaf(-x,wp::index(factors,lane,i),y);
        }
        if(lane<10) wp::index(search,68+node*10+lane)=y;
    }
#endif
""")
def _back(
    factors: wp.array2d[float],
    index: wp.array[int],
    search: wp.array[float],
    node: int,
    lane: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _expand(
    done: wp.array[bool],
    plan: wp.array3d[int],
    factors: wp.array4d[float],
    index: wp.array3d[int],
    search: wp.array2d[float],
    phase: int,
):
    w, i, lane = wp.tid()
    if not done[w] and plan[w, i + 3, 0] == phase:
        _back(factors[w, i], index[w, i], search[w], i, lane)


class SchurSolve(ComponentSolve):
    fast = False
    inplace = False
    panels = False
    tiled = False

    def __init__(self, src, count):
        super().__init__(src, count)
        np.testing.assert_array_equal(src.tree_dofadr, [0, 14, 28, *range(68, 268, 10)])
        self.starts = wp.array(np.r_[src.tree_dofadr, DIM], dtype=int)
        self.plan = wp.empty((count, TREES, 2), dtype=int)
        self.work = None if self.inplace else wp.empty((count, DIM, DIM), dtype=float)
        self.rhs = wp.empty((count, DIM), dtype=float)
        self.factors = wp.empty((count, 20, 10, 80), dtype=float)
        self.index = wp.empty((count, 20, 69), dtype=int)

    def solve(self, ctx):
        n = self.groups.shape[0]
        work = ctx.h if self.inplace else self.work
        wp.launch_tiled(
            _edges if self.inplace else _graph,
            dim=(n, TREES),
            block_dim=256 if self.inplace else 128,
            inputs=[
                ctx.done,
                ctx.h,
                ctx.grad,
                self.starts,
                self.tree,
                *([] if self.inplace else [work]),
                self.rhs,
                self.groups,
            ],
        )
        wp.launch_tiled(
            _plan,
            dim=n,
            block_dim=32,
            inputs=[ctx.done, self.groups, self.plan, self.inplace],
        )
        self.factor(ctx, work)

    def factor(self, ctx, work):
        n = self.groups.shape[0]
        for stage in range(3):
            wp.launch_tiled(
                reduce_panel if self.panels else _reduce,
                dim=(n, 20),
                block_dim=128,
                inputs=[
                    ctx.done,
                    self.plan,
                    *([] if self.panels else [self.tree]),
                    work,
                    self.rhs,
                    self.factors,
                    self.index,
                    self.fault,
                    stage,
                ],
            )
        wp.launch_tiled(
            _eliminate,
            dim=(n, TREES),
            block_dim=256 if self.fast else 128,
            inputs=[
                ctx.done,
                work,
                self.rhs,
                self.tree,
                self.order,
                self.groups,
                self.tail,
                ctx.search,
                self.fault,
                self.fast,
                self.tiled,
            ],
        )
        for stage in (2, 1, 0):
            wp.launch_tiled(
                expand_panel if self.panels else _expand,
                dim=(n, 20),
                block_dim=128,
                inputs=[
                    ctx.done,
                    self.plan,
                    self.factors,
                    self.index,
                    ctx.search,
                    stage,
                ],
            )
        wp.launch_tiled(
            _norms,
            dim=n,
            block_dim=128,
            inputs=[
                ctx.done,
                ctx.grad,
                ctx.search,
                ctx.search_dot,
                ctx.newton_decrement,
            ],
        )


class CoreSolve(SchurSolve):
    fast = True


class InplaceSolve(CoreSolve):
    inplace = True


class PanelSolve(InplaceSolve):
    panels = True


class TileSolve(PanelSolve):
    tiled = True
