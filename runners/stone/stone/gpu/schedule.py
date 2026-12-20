"""Issue fewer blocks for live C10 Schur fronts, without assuming graph topology.

All 23 slots remain representable. One warp derives four stable work lists
from the full symbolic plan. The fixed number of workers per phase affects
occupancy only. Blocks consume additional entries with a uniform stride.
All numeric solves and the original dense remainder are unchanged.

Initialize just the upper-triangle blocks read by those solves. The mask is
rebuilt from all constraint rows on every substep. Include both Schur fill
and the dense transitive closure of every remaining component. No previous
state or numerically estimated sparsity is used.
"""

import warp as wp

from .assembly import QUADRATIC, Assembly
from .components import _component, _norms
from .panels import _front, _substitute
from .schur import _rounds
from .symbolic import SymbolicSolve, _links


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    // Only this warp wrote rows and phase labels in _rounds.
    __syncwarp();
    int phase=lane<23?wp::index(plan,lane,0):-1;
    int mask=lane<23?wp::index(rows,lane):0;
    #pragma unroll
    for(int p=0;p<4;++p) {
        bool keep=(p==3)?(mask!=0):(lane>=3 && phase==p);
        unsigned int valid=__ballot_sync(0xffffffff,keep);
        if(keep) {
            int rank=__popc(valid & ((1u<<lane)-1));
            wp::index(work,p,rank+1)=(p==3)?mask:lane-3;
        }
        if(!lane) wp::index(work,p,0)=__popc(valid);
    }
#endif
""")
def _enqueue(
    rows: wp.array[int], plan: wp.array2d[int], work: wp.array2d[int], lane: int
): ...


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    __syncthreads();
#endif
""")
def _barrier(): ...


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    __syncwarp();
    // Each eliminated node stores its upper-horizon neighbours. Each
    // root stores a complete connected component of the reduced graph.
    unsigned key=lane<23?wp::index(plan,lane,1):0u;
    unsigned core=lane<23?wp::index(roots,lane):0u;
    unsigned mask=key;
    #pragma unroll
    for(int k=0;k<23;++k) {
        unsigned support=__shfl_sync(0xffffffff,key,k);
        unsigned clique=__shfl_sync(0xffffffff,core,k);
        if(support & (1u<<lane)) mask|=1u<<k;
        if(clique & (1u<<lane)) mask|=clique;
    }
    if(lane<23) wp::index(strips,lane)=mask & ~((2u<<lane)-1);
#endif
""")
def _mark(
    roots: wp.array[int], plan: wp.array2d[int], strips: wp.array[int], lane: int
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
    work: wp.array3d[int],
    strips: wp.array2d[int],
):
    w, t = wp.tid()
    _links(blocks[w], first[w], width[w], address[w], col[w, 0], tree, rows[w], t)
    if t < 32:
        _rounds(rows[w], plan[w], t, False)
        _enqueue(rows[w], plan[w], work[w], t)
        _mark(rows[w], plan[w], strips[w], t)


@wp.kernel(enable_backward=False, grid_stride=False)
def _reduce(
    done: wp.array[bool],
    work: wp.array3d[int],
    plan: wp.array3d[int],
    a: wp.array3d[float],
    rhs: wp.array2d[float],
    factors: wp.array4d[float],
    index: wp.array3d[int],
    fault: wp.array[int],
    phase: int,
    stride: int,
):
    w, b, lane = wp.tid()
    if done[w]:
        return
    n = work[w, phase, 0]
    for j in range(b + 1, n + 1, stride):
        i = work[w, phase, j]
        _front(
            a[w],
            rhs[w],
            plan[w, i + 3, 1],
            factors[w, i],
            index[w, i],
            fault,
            w,
            i,
            lane,
        )
        if j + stride <= n:
            _barrier()


@wp.kernel(enable_backward=False, grid_stride=False)
def _core(
    done: wp.array[bool],
    h: wp.array3d[float],
    grad: wp.array2d[float],
    tree: wp.array[int],
    order: wp.array[int],
    work: wp.array3d[int],
    tail: wp.array2d[float],
    search: wp.array2d[float],
    fault: wp.array[int],
    stride: int,
):
    w, b, lane = wp.tid()
    if done[w]:
        return
    n = work[w, 3, 0]
    for j in range(b + 1, n + 1, stride):
        mask = work[w, 3, j]
        _component(
            h[w],
            grad[w],
            tree,
            order,
            mask,
            tail[w],
            search[w],
            fault,
            w,
            lane,
            True,
            True,
        )
        if j + stride <= n:
            _barrier()


@wp.kernel(enable_backward=False, grid_stride=False)
def _expand(
    done: wp.array[bool],
    work: wp.array3d[int],
    factors: wp.array4d[float],
    index: wp.array3d[int],
    search: wp.array2d[float],
    phase: int,
    stride: int,
):
    w, b, lane = wp.tid()
    if done[w]:
        return
    n = work[w, phase, 0]
    for j in range(b + 1, n + 1, stride):
        i = work[w, phase, j]
        _substitute(factors[w, i], index[w, i], search[w], i, lane)
        if j + stride <= n:
            _barrier()


class ScheduledSolve(SymbolicSolve):
    workers = (16, 5, 2, 4)
    core_threads = 256

    def __init__(self, src, count):
        super().__init__(src, count)
        self.queue = wp.empty((count, 4, 24), dtype=int)
        self.strips = wp.empty((count, 23), dtype=int)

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
                self.queue,
                self.strips,
            ],
        )

    def factor(self, ctx, work):
        n = self.groups.shape[0]
        for phase in range(3):
            slots = self.workers[phase]
            wp.launch_tiled(
                _reduce,
                dim=(n, slots),
                block_dim=128,
                inputs=[
                    ctx.done,
                    self.queue,
                    self.plan,
                    work,
                    self.rhs,
                    self.factors,
                    self.index,
                    self.fault,
                    phase,
                    slots,
                ],
            )
        wp.launch_tiled(
            _core,
            dim=(n, self.workers[3]),
            block_dim=self.core_threads,
            inputs=[
                ctx.done,
                work,
                self.rhs,
                self.tree,
                self.order,
                self.queue,
                self.tail,
                ctx.search,
                self.fault,
                self.workers[3],
            ],
        )
        for phase in (2, 1, 0):
            slots = self.workers[phase]
            wp.launch_tiled(
                _expand,
                dim=(n, slots),
                block_dim=128,
                inputs=[
                    ctx.done,
                    self.queue,
                    self.factors,
                    self.index,
                    ctx.search,
                    phase,
                    slots,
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


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    int begin=node<3?node*14:68+10*(node-3);
    int size=node<2?14:node==2?40:10;
    // M is block diagonal by tree. Read all actual coefficients, including
    // active DOF friction. Cover full 32-byte sectors where possible.
    for(int entry=t;entry<size*size;entry+=WP_TILE_BLOCK_DIM) {
        int i=begin+entry/size, j=begin+entry%size;
        if(j>=i) {
            int k=wp::index(id,j,i);
            float x=(k>=0)?wp::index(mass,k):0.0f;
            if(i==j && nf>0) {
                int f=wp::index(friction,i);
                if(f>=0 && wp::index(state,f)==quad) x+=wp::index(d,f);
            }
            wp::index(h,i,j)=x;
        }
    }
    // All potentially live blocks from the current elimination plan,
    // including initially zero edges created during elimination.
    unsigned remaining=mask;
    while(remaining) {
        int k=__ffs(remaining)-1;
        int lo=k<3?k*14:68+10*(k-3);
        int len=k<2?14:k==2?40:10;
        for(int entry=t;entry<size*len;entry+=WP_TILE_BLOCK_DIM) {
            int i=begin+entry/len, j=lo+entry%len;
            wp::index(h,i,j)=0.0f;
        }
        remaining&=remaining-1;
    }
    if(node==0 && t+268<h.shape[1])wp::index(h,268+t,268+t)=1.0f;
#endif
""")
def _seed(
    id: wp.array2d[int],
    mass: wp.array[float],
    nf: int,
    friction: wp.array[int],
    state: wp.array[int],
    d: wp.array[float],
    h: wp.array2d[float],
    mask: int,
    node: int,
    t: int,
    quad: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def _initialize(
    strips: wp.array2d[int],
    indices: wp.array2d[int],
    mass: wp.array2d[float],
    nf: wp.array[int],
    friction: wp.array2d[int],
    state: wp.array2d[int],
    regularizer: wp.array2d[float],
    done: wp.array[bool],
    h: wp.array3d[float],
):
    w, k, lane = wp.tid()
    if not done[w]:
        _seed(
            indices,
            mass[w],
            nf[w],
            friction[w],
            state[w],
            regularizer[w],
            h[w],
            strips[w, k],
            k,
            lane,
            QUADRATIC,
        )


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
    stride: int,
    width: int,
):
    w, slot, lane = wp.tid()
    if done[w] or not changed[w]:
        return
    for b in range(slot, live[w], stride):
        j = start[w, b]
        size = nnz[w, j]
        base = address[w, j]
        for k in range(lane, size, width):
            s = float(0.0)  # noqa: UP018 -- Warp accumulator
            for u in range(rows[w, b]):
                s += jac[w, 0, base + k + u * size] * forces[w, j + u]
            if s != 0.0:
                wp.atomic_add(out, w, col[w, 0, base + k], s)


class ScheduledAssembly(Assembly):
    def __init__(self, m, d, solve, *, poison=False):
        super().__init__(m, d)
        self.strips = solve.strips
        self.poison = poison

    width, slots = 8, 224

    def scatter(self, ctx, changed):
        d = self.d
        e = d.efc
        wp.launch(
            _scatter,
            dim=(d.nworld, self.slots, self.width),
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
                self.slots,
                self.width,
            ],
        )
        self.scatters += 1

    def initialize(self, done, h, launch=wp.launch):
        d = self.d
        if h.shape != (d.nworld, self.m.nv_pad, self.m.nv_pad):
            raise ValueError("unexpected Newton scratch size")
        if self.poison:
            h.fill_(float("nan"))
        wp.launch_tiled(
            _initialize,
            dim=(d.nworld, 23),
            block_dim=128,
            inputs=[
                self.strips,
                self.m.M_elemid,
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


class OneWorker(ScheduledSolve):
    """Test the strided fallbacks with all stages forced to a single worker."""

    workers = (1, 1, 1, 1)
