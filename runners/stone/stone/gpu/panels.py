"""Register Cholesky for the twenty 10-DOF blocks in the C10 Schur solve.

One warp holds an entire 10-row front. Each lane owns up to three columns.
The original 128-thread block applies the resulting Schur update, retaining
the normal coupling between any two neighbours of the eliminated node.
"""

import warp as wp


@wp.func_native(r"""
#ifdef __CUDA_ARCH__
    __shared__ int id[80], count;
    __shared__ float panel[10][81];
    if (t<32) {
        // Tree order was verified before capture. List neighbour columns in
        // ascending DOF order. At most three neighbours, at most 68 columns.
        if(t<10) id[t]=68+node*10+t;
        int n=10;
        unsigned int remaining=support;
        while(remaining) {
            int tree=__ffs(remaining)-1;
            int start=tree<3?tree*14:68+(tree-3)*10;
            int len=tree<2?14:(tree==2?40:10);
            if(t<len) id[n+t]=start+t;
            if(t+32<len) id[n+t+32]=start+t+32;
            n+=len;
            remaining&=remaining-1;
        }
        if(!t) {count=n; wp::index(index,0)=n;}
        __syncwarp();
        float col[3][10];
        #pragma unroll
        for(int r=0;r<3;++r) {
            int j=t+32*r;
            int v=(j<n)?id[j]:0;
            if(j>=10 && j<n) wp::index(index,j-9)=v;
            #pragma unroll
            for(int i=0;i<10;++i) {
                int u=68+node*10+i;
                col[r][i]=j>n ? 0.0f : (j==n ? wp::index(rhs,u) :
                    (u<v ? wp::index(a,u,v) : wp::index(a,v,u)));
            }
        }
        #pragma unroll
        for(int k=0;k<10;++k) {
            float diag=__shfl_sync(0xffffffff,col[0][k],k);
            if(t==0 && (!(diag>0.0f) || !isfinite(diag)))
                atomicOr(&wp::index(fault,world),1);
            float inv=rsqrtf(diag);
            col[0][k]=(t==k)?inv:col[0][k]*inv;
            col[1][k]*=inv;
            col[2][k]*=inv;
            #pragma unroll
            for(int i=k+1;i<10;++i) {
                float f=-__shfl_sync(0xffffffff,col[0][k],i);
                col[0][i]=fmaf(f,col[0][k],col[0][i]);
                col[1][i]=fmaf(f,col[1][k],col[1][i]);
                col[2][i]=fmaf(f,col[2][k],col[2][i]);
            }
        }
        #pragma unroll
        for (int r=0;r<3;++r) {
            int j=t+32*r;
            if(j<=n) {
                #pragma unroll
                for (int k=0;k<10;++k) {
                    panel[k][j]=col[r][k];
                    wp::index(factors,k,j)=col[r][k];
                }
            }
        }
    }
    __syncthreads();
    const int n=count, cols=n-10;
    // Upper triangle of [B | g]^T [B | g], excluding g^T g.
    for(int f=t;f<cols*(cols+3)/2;f+=WP_TILE_BLOCK_DIM) {
        int d=static_cast<int>(sqrtf(2.0f*f+0.25f)-0.5f);
        int i=f-d*(d+1)/2+10, j=d+10;
        float value=0.0f;
        #pragma unroll
        for(int k=0;k<10;++k) value=fmaf(panel[k][i],panel[k][j],value);
        if(j==n) atomicAdd(&wp::index(rhs,id[i]),-value);
        else atomicAdd(&wp::index(a,id[i],id[j]),-value);
    }
#endif
""")
def _front(
    a: wp.array2d[float],
    rhs: wp.array[float],
    support: int,
    factors: wp.array2d[float],
    index: wp.array[int],
    fault: wp.array[int],
    world: int,
    node: int,
    t: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def reduce_panel(
    done: wp.array[bool],
    plan: wp.array3d[int],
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
    // Load the whole triangular pivot block before substitution. Keep the
    // same reduction order for every external dot product as the tiled path.
    __shared__ float out[10], upper[10][11];
    int n=wp::index(index,0);
    if(t<100 && t%10>=t/10)
        upper[t/10][t%10]=wp::index(factors,t/10,t%10);
    for(int i=t/32;i<10;i+=WP_TILE_BLOCK_DIM/32) {
        float sum=0.0f;
        for(int j=10+t%32;j<n;j+=32)
            sum=fmaf(wp::index(factors,i,j),wp::index(search,wp::index(index,j-9)),sum);
        for(int k=16;k>0;k/=2) sum+=__shfl_down_sync(0xffffffff,sum,k);
        if(!(t%32)) out[i]=-sum-wp::index(factors,i,n);
    }
    __syncthreads();
    if (t<32) {
        float y=t<10?out[t]:0.0f;
        #pragma unroll
        for(int i=9;i>=0;--i) {
            if(t==i) y*=upper[i][i];
            float x=__shfl_sync(0xffffffff,y,i);
            if(t<i) y=fmaf(-x,upper[t][i],y);
        }
        if(t<10) wp::index(search,68+node*10+t)=y;
    }
#endif
""")
def _substitute(
    factors: wp.array2d[float],
    index: wp.array[int],
    search: wp.array[float],
    node: int,
    t: int,
): ...


@wp.kernel(enable_backward=False, grid_stride=False)
def expand_panel(
    done: wp.array[bool],
    plan: wp.array3d[int],
    factors: wp.array4d[float],
    index: wp.array3d[int],
    search: wp.array2d[float],
    phase: int,
):
    w, i, lane = wp.tid()
    if not done[w] and plan[w, i + 3, 0] == phase:
        _substitute(factors[w, i], index[w, i], search[w], i, lane)
