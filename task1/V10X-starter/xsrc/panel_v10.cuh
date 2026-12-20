#pragma once
// For a single 16x16 owner on a level there are no control decisions
// inside the register recurrence. Delay reporting invalid pivots until the
// end of the warp. Replay is rejected if any reciprocal or pivot is invalid.
__device__ __forceinline__ double refinedInverse(double a){
    double x;
    asm("rcp.approx.ftz.f64 %0, %1;" : "=d"(x):"d"(a));
    x=fma(x,fma(-a,x,1.),x);
    x=fma(x,fma(-a,x,1.),x);
    return x;
}
template<int MODE> __device__ __forceinline__ void panel16(Context g,Node z,int b){
    int lane=threadIdx.x&31,warp=threadIdx.x>>5;
    if(b>=z.w&&b>=z.m)return;
    bool rect=MODE>=2 && z.scatter==-1;
    for(int j=lane;j<256 && b+(j>>4)<z.m;j+=32){
        int addr=z.left+16*b+j;
        if(rect){
            int row=g.rows[z.ri+b+(j>>4)];
            g.left[addr]=g.mat[g.rp[row+1]-g.n+z.start+(j&15)];
        }else g.left[addr]=getValue(g,g.li[addr]);
    }
    if(b>=z.w)return;
    int col=b+lane-16;
    double a[16];
    if(rect){
        int key=lane<16?z.start+lane:col<z.w?g.mapCols[z.ci+col]:-1;
        #pragma unroll
        for(int i=0;i<16;i++){
            int row=z.start+i;
            int address=key==g.n?g.nnz+row:g.rp[row+1]-g.n+key;
            a[i]=key<0?0.:g.mat[address];
        }
    }else{
        #pragma unroll
        for(int i=0;i<16;i++){
            int id=lane<16?z.diag+lane*16+i:z.out+col*16+i;
            int addr=lane<16?g.diag[id]:col<z.w?g.ui[id]:-1;
            a[i]=getValue(g,addr);
        }
    }
    int bad=0;
    if constexpr(MODE==4){
    // Block Gauss-Jordan, two pivots per reciprocal. Reject invalid blocks.
    // Evaluate the 2x2 determinant with a compensated cross product.
    #pragma unroll
    for(int k=0;k<16;k+=2){
        double aa=__shfl_sync(FULL,a[k],k);
        double ba=__shfl_sync(FULL,a[k+1],k);
        double ab=__shfl_sync(FULL,a[k],k+1);
        double bb=__shfl_sync(FULL,a[k+1],k+1);
        double p=ab*ba;
        double det=fma(aa,bb,-p)-fma(ab,ba,-p);
        double inv=__drcp_rn(det);
        if(!(fabs(aa)>1.e-30&&fabs(det)>1.e-30*fabs(aa))||!isfinite(inv)||!isfinite(det))bad|=1<<k;
        double x=fma(bb,a[k],-ab*a[k+1])*inv;
        double y=fma(aa,a[k+1],-ba*a[k])*inv;
        #pragma unroll
        for(int j=0;j<16;j++)if(j!=k&&j!=k+1){
            double u=__shfl_sync(FULL,a[j],k);
            double v=__shfl_sync(FULL,a[j],k+1);
            a[j]=fma(-v,y,fma(-u,x,a[j]));
        }
        a[k]=x;a[k+1]=y;
    }

    }else{
    #pragma unroll
    for(int k=0;k<16;k++){
        double d=__shfl_sync(FULL,a[k],k);
        double inv=MODE==3?refinedInverse(d):__drcp_rn(d);
        if(!(fabs(d)>1.e-30)||!isfinite(d)||!isfinite(inv))bad|=1<<k;
        double v=a[k]*inv;
        #pragma unroll
        for(int j=0;j<16;j++)if(j!=k){
            double l=__shfl_sync(FULL,a[j],k);
            a[j]=fma(-v,l,a[j]);
        }
        a[k]=v;
    }
    }
    if(!lane&&bad)atomicCAS(g.fail,0,z.start+__ffs(bad));
    __shared__ double scratch[4][16][17];
    if(lane>=16){
        #pragma unroll
        for(int i=0;i<16;i++)scratch[warp][i][lane-16]=a[i];
    }
    __syncwarp();
    for(int j=lane;j<256&&b+(j>>4)<z.w;j+=32)
        g.out[z.out+16*b+j]=scratch[warp][j&15][j>>4];
}
template<int MODE> __global__ void ownerPanel(Context g,Node z){
    TRACK_CTA();
    panel16<MODE>(g,z,((blockIdx.x*blockDim.x+threadIdx.x)>>5)*16);
}
__global__ void groupPanel(Context g,int first,int last){
    TRACK_CTA();
    int i=first+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i>=last)return;
    Tile a=g.panels[i];
    panel16<2>(g,g.nodes[a.node],a.block);
}

__global__ void pairedPanels(Context g,int first,int last){
    int i=first+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i>=last)return;
    Tile a=g.panels[i];
    panel16<4>(g,g.nodes[a.node],a.block);
}
