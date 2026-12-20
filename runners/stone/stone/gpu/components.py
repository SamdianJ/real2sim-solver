"""C10-specific Newton direction. Compile topology, never bake contact values.

Connected components of the current upper Hessian are independent SPD
systems. Compute the transitive closure of the 23-tree graph on every
factorization. Within a component, eliminate using the current nonzero
neighbours, including every fill-in. This also handles an unexpected contact
coupling previously independent arms, cartons or nested trays.
"""

from contextlib import contextmanager
from threading import RLock
from unittest.mock import patch

import numpy as np
import warp as wp
from mujoco_warp._src import solver, types

LOCK = RLock()
DIM = 268
TREES = 23


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    __shared__ unsigned int m[23];
    if (lane<23) m[lane] = 1u << lane;
    __syncthreads();
    // One warp visits each row. Only the upper triangle is defined.
    for (int i=lane/32; i<268; i+=WP_TILE_BLOCK_DIM/32) {
        int a=wp::index(tree,i);
        unsigned int bits=0;
        for (int j=i+1+lane%32; j<268; j+=32) {
            if (wp::index(h,i,j)!=0.0f) bits |= 1u << wp::index(tree,j);
        }
        for(int offset=16;offset>0;offset>>=1)
            bits |= __shfl_down_sync(0xffffffff,bits,offset);
        if ((lane%32)==0 && bits) atomicOr(m+a,bits);
    }
    __syncthreads();
    if (lane<32) {
        unsigned int row=lane<23?m[lane]:0u;
        for (int i=0;i<23;++i)
            if (__shfl_sync(0xffffffff,row,i) & (1u<<lane)) row |= 1u<<i;
        for (int i=0;i<23;++i) {
            unsigned int through=__shfl_sync(0xffffffff,row,i);
            if ((row>>i)&1u) row |= through;
        }
        if (lane<23) wp::index(groups,lane)=(__ffs(row)-1==lane) ? static_cast<int>(row) : 0;
    }
#endif
""")
def _partition(
    h: wp.array2d[float], tree: wp.array[int], groups: wp.array[int], lane: int
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _find(
    done: wp.array[bool],
    h: wp.array3d[float],
    tree: wp.array[int],
    groups: wp.array2d[int],
):
    w, lane = wp.tid()
    if not done[w]:
        _partition(h[w], tree, groups[w], lane)


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    // Store a packed triangle in shared memory. At most one component
    // (n>=137) can need the overflow area in an entire 268-DOF world.
    constexpr int CAP=9360;
    __shared__ float tile[CAP], rhs[268], coef[268], inv[268];
    __shared__ int perm[268], col[268], count, size;
    const int t=lane, thread=t%32;
    if(t<32) {
        int base=0;
        for(int k=0;k<268;k+=32) {
            int i=(k+thread<268)?wp::index(order,k+thread):0;
            bool keep=(k+thread<268) && ((mask>>wp::index(tree,i))&1);
            unsigned int valid=__ballot_sync(0xffffffff,keep);
            if(keep) perm[base+__popc(valid & ((1u<<thread)-1))]=i;
            base+=__popc(valid);
        }
        if(!t) size=base;
    }
    __syncthreads();
    const int n=size;
    if (fast && n<=80) {
        // After Schur reduction the connected core is usually just the tray
        // and/or wrists. Keep the augmented triangle bank-interleaved and
        // use one synchronization per pivot. Every fill entry is retained.
        constexpr int stride=81;
        for (int i=t/32;i<n;i+=WP_TILE_BLOCK_DIM/32) {
            int u=perm[i];
            for (int j=i+thread;j<n;j+=32) {
                int v=perm[j];
                tile[stride*i+j]=u<v?wp::index(h,u,v):wp::index(h,v,u);
            }
            if (!thread) tile[stride*i+n]=wp::index(grad,u);
        }
        __syncthreads();
        if (panels) {
            // Eliminate eight rows in registers on the first warp. Share
            // the updated panel once, then apply its rank-eight update
            // across all warps. Preserve the scalar pivot and FMA order.
            WP_PRAGMA_NO_UNROLL
            for (int base=0;base<n;base+=8) {
                if (t<32) {
                    float row[3][8];
                    #pragma unroll
                    for(int r=0;r<3;++r) {
                        int j=base+32*r+t;
                        #pragma unroll
                        for(int i=0;i<8;++i)
                            row[r][i]=(j<=n && base+i<n && base+i<=j) ?
                               tile[stride*(base+i)+j] : 0.0f;
                    }
                    #pragma unroll
                    for(int p=0;p<8;++p) {
                        float diag=__shfl_sync(0xffffffff,row[0][p],p);
                        float recip=base+p<n ? 1.0f/diag : 0.0f;
                        if(!t && base+p<n) {
                            if(!(diag>0.0f) || !isfinite(diag))
                                atomicOr(&wp::index(fault,world),1);
                            inv[base+p]=recip;
                        }
                        #pragma unroll
                        for(int i=p+1;i<8;++i) {
                            float a=-__shfl_sync(0xffffffff,row[0][p],i)*recip;
                            #pragma unroll
                            for(int r=0;r<3;++r)
                                row[r][i]=fmaf(a,row[r][p],row[r][i]);
                        }
                    }
                    #pragma unroll
                    for(int r=0;r<3;++r) {
                        int j=base+t+32*r;
                        if (j<=n) {
                            #pragma unroll
                            for(int i=0;i<8;++i)
                                if(base+i<n && j>=base+i)
                                    tile[stride*(base+i)+j]=row[r][i];
                        }
                    }
                }
                __syncthreads();
                for(int i=base+8+t/32;i<n;i+=WP_TILE_BLOCK_DIM/32) {
                    for(int j=i+thread;j<=n;j+=32) {
                        float v=tile[stride*i+j];
                        #pragma unroll
                        for(int p=0;p<8;++p) {
                            int k=base+p;
                            v=fmaf(-tile[stride*k+i]*inv[k],tile[stride*k+j],v);
                        }
                        tile[stride*i+j]=v;
                    }
                }
                __syncthreads();
            }
        } else {
        WP_PRAGMA_NO_UNROLL
        for (int k=0;k<n;++k) {
            float pivot=tile[stride*k+k];
            float reciprocal=1.0f/pivot;
            if (!t) {
                if (!(pivot>0.0f) || !isfinite(pivot))
                    atomicOr(&wp::index(fault,world),1);
                inv[k]=reciprocal;
            }
            for(int i=k+1+t/32;i<n;i+=WP_TILE_BLOCK_DIM/32) {
                float a=-tile[stride*k+i]*reciprocal;
                if (a!=0.0f) {
                    for(int j=i+thread;j<=n;j+=32)
                        tile[stride*i+j]=fmaf(a,tile[stride*k+j],tile[stride*i+j]);
                }
            }
            __syncthreads();
        }
        }
        // Column substitution with three registers per lane. No shared
        // read-after-write dependency between rows of the back solve.
        if(t<32) {
            float y0=t<n?tile[stride*t+n]:0.0f;
            float y1=t+32<n?tile[stride*(t+32)+n]:0.0f;
            float y2=t+64<n?tile[stride*(t+64)+n]:0.0f;
            for(int k=n-1;k>=0;--k) {
                float r=k<32?y0:(k<64?y1:y2);
                float x=__shfl_sync(0xffffffff,r,k&31)*inv[k];
                if(t<k) y0=fmaf(-x,tile[stride*t+k],y0);
                else if(t==k) y0=x;
                if(t+32<k) y1=fmaf(-x,tile[stride*(t+32)+k],y1);
                else if(t+32==k) y1=x;
                if(t+64<k) y2=fmaf(-x,tile[stride*(t+64)+k],y2);
                else if(t+64==k) y2=x;
            }
            if(t<n) wp::index(search,perm[t])=-y0;
            if(t+32<n) wp::index(search,perm[t+32])=-y1;
            if(t+64<n) wp::index(search,perm[t+64])=-y2;
        }
        return;
    }
    auto off=[n](int i,int j) {return (i*(2*n-i-1))/2+j;};
    auto get=[&](int k) {return k<CAP?tile[k]:wp::index(tail,k-CAP);};
    auto put=[&](int k,float v) {
        if(k<CAP) tile[k]=v;
        else wp::index(tail,k-CAP)=v;
    };
    for(int i=t/32;i<n;i+=WP_TILE_BLOCK_DIM/32) {
        int u=perm[i];
        if(thread==0) rhs[i]=wp::index(grad,u);
        for(int j=i+thread;j<n;j+=32) {
            int v=perm[j];
            put(off(i,j),u<v?wp::index(h,u,v):wp::index(h,v,u));
        }
    }
    __syncthreads();
    // Symmetric elimination of each scalar pivot. No magnitude threshold.
    WP_PRAGMA_NO_UNROLL
    for(int k=0;k<n;++k) {
        if(t<32) {
            if(t==0) {
                float a=get(off(k,k));
                if(!(a>0.0f) || !isfinite(a)) atomicOr(&wp::index(fault,world),1);
                inv[k]=1.0f/a;
                rhs[k]*=inv[k];
            }
            int base=0;
            for(int j=k+1;j<n;j+=32) {
                float a=j+thread<n?get(off(k,j+thread)):0.0f;
                unsigned int live=__ballot_sync(0xffffffff,a!=0.0f);
                if(a!=0.0f) {
                    int dst=base+__popc(live & ((1u<<thread)-1));
                    coef[dst]=a; col[dst]=j+thread;
                }
                base+=__popc(live);
            }
            if(!t) count=base;
        }
        __syncthreads();
        const int c=count;
        for(int p=t;p<c*(c+1)/2;p+=WP_TILE_BLOCK_DIM) {
            int j=static_cast<int>(sqrtf(2.0f*p+0.25f)-0.5f);
            int i=p-j*(j+1)/2;
            int entry=off(col[i],col[j]);
            put(entry,fmaf(-coef[i]*inv[k],coef[j],get(entry)));
            if(i==j) rhs[col[i]]=fmaf(-coef[i],rhs[k],rhs[col[i]]);
        }
        __syncthreads();
    }
    if(t<32) {
        for(int k=n-1;k>=0;--k) {
            float x=0.0f;
            for(int j=k+1+thread;j<n;j+=32)
                x=fmaf(get(off(k,j)),rhs[j],x);
            for(int d=16;d>0;d>>=1) x+=__shfl_down_sync(0xffffffff,x,d);
            if(!thread) rhs[k]=fmaf(-inv[k],x,rhs[k]);
            __syncwarp();
        }
        for(int j=t;j<n;j+=32) wp::index(search,perm[j])=-rhs[j];
    }
#endif
""")
def _component(
    h: wp.array2d[float],
    grad: wp.array[float],
    tree: wp.array[int],
    order: wp.array[int],
    mask: int,
    tail: wp.array[float],
    search: wp.array[float],
    fault: wp.array[int],
    world: int,
    lane: int,
    fast: bool,
    panels: bool,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _eliminate(
    done: wp.array[bool],
    h: wp.array3d[float],
    grad: wp.array2d[float],
    tree: wp.array[int],
    order: wp.array[int],
    groups: wp.array2d[int],
    tail: wp.array2d[float],
    search: wp.array2d[float],
    fault: wp.array[int],
    fast: bool,
    panels: bool,
):
    w, i, lane = wp.tid()
    if not done[w] and groups[w, i] != 0:
        _component(
            h[w],
            grad[w],
            tree,
            order,
            groups[w, i],
            tail[w],
            search[w],
            fault,
            w,
            lane,
            fast,
            panels,
        )


@wp.kernel(enable_backward=False, grid_stride=False)
def _norms(
    done: wp.array[bool],
    grad: wp.array2d[float],
    search: wp.array2d[float],
    norm: wp.array[float],
    dec: wp.array[float],
):
    w, i = wp.tid()
    if done[w]:
        return
    partial = wp.vec2(0.0)
    for j in range(i, DIM, 128):
        x = search[w, j]
        partial = partial + wp.vec2(x * x, -x * grad[w, j])
    total = wp.tile_reduce(wp.add, wp.tile(partial, preserve_type=True))
    if i == 0:
        norm[w] = total[0][0]
        dec[w] = total[0][1]


class ComponentSolve:
    def __init__(self, src, count):
        if (src.nv, src.ntree) != (DIM, TREES):
            raise ValueError("expected the 23 rigid trees of Stone")
        tree = src.dof_treeid.copy()
        self.tree = wp.array(tree, dtype=int)
        # Descendants before roots. Start at the far end of the tray stack.
        sequence = (*range(12, 2, -1), *range(13, 23), 0, 1, 2)
        order = np.concatenate([np.flatnonzero(tree == i)[::-1] for i in sequence])
        np.testing.assert_array_equal(np.sort(order), np.arange(DIM))
        self.order = wp.array(order, dtype=int)
        self.groups = wp.zeros((count, TREES), dtype=int)
        self.tail = wp.empty((count, DIM * (DIM + 1) // 2 - 9360), dtype=float)
        self.fault = wp.zeros(count, dtype=int)
        self.calls = 0

    def solve(self, ctx):
        n = self.groups.shape[0]
        wp.launch_tiled(
            _find,
            dim=n,
            inputs=[ctx.done, ctx.h, self.tree, self.groups],
            block_dim=256,
        )
        wp.launch_tiled(
            _eliminate,
            dim=(n, TREES),
            inputs=[
                ctx.done,
                ctx.h,
                ctx.grad,
                self.tree,
                self.order,
                self.groups,
                self.tail,
                ctx.search,
                self.fault,
                False,
                False,
            ],
            block_dim=128,
        )
        wp.launch_tiled(
            _norms,
            dim=n,
            inputs=[
                ctx.done,
                ctx.grad,
                ctx.search,
                ctx.search_dot,
                ctx.newton_decrement,
            ],
            block_dim=128,
        )

    @contextmanager
    def capture(self, m, d):
        if not (
            m.is_sparse
            and m.opt.solver == types.SolverType.NEWTON
            and m.opt.cone == types.ConeType.ELLIPTIC
            and d.qpos.device.is_cuda
        ):
            raise ValueError("C10 CUDA sparse elliptic Newton only")
        orig = solver._cholesky_factorize_solve

        def dispatch(
            model, data, ctx, skip_unchanged=False, skip_noflip=False, compact=False
        ):
            if model is not m or data is not d:
                return orig(model, data, ctx, skip_unchanged, skip_noflip, compact)
            if skip_unchanged or skip_noflip or compact:
                raise RuntimeError("incompatible solver path")
            self.calls += 1
            self.solve(ctx)

        with LOCK, patch.object(solver, "_cholesky_factorize_solve", dispatch):
            before = self.calls
            yield
            if self.calls == before:
                raise RuntimeError("no Newton systems intercepted")
