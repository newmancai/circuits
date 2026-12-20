#pragma once
// Residual and correction use original CSR coordinates and the just-built
// factors. No reference solution is available to these kernels.
struct Partial {double sum,error,norm;};
struct Quality {
    int *rp,*ci,*wide;
    double *res,*delta;
    Tile *jobs,*chunks;
    Partial *partial;
    int *begin,width;
    double tolerance;
};
__device__ __forceinline__ void writeResidual(Context g,Quality q,int i,double r,double norm){
    q.res[i]=r;
    if(!isfinite(r)||!isfinite(norm))atomicCAS(g.fail,0,-2);
    else if(fabs(r)>q.tolerance*fmax(norm,1.e-300))atomicExch(g.fail+1,1);
}
template<int Width,bool SPLIT=false> __global__ void checkRows(Context g,Quality q){
    TRACK_CTA();
    constexpr bool wide=Width>32;
    int i=SPLIT?q.chunks[blockIdx.x].node:wide?q.wide[blockIdx.x]:(blockIdx.x*blockDim.x+threadIdx.x)/Width;
    int lane=threadIdx.x&(Width-1);
    if(i>=g.n)return;
    int lo=q.rp[i],hi=q.rp[i+1];
    if(!wide&&hi-lo>256)return;
    bool first=true;
    if(SPLIT){
        first=lo==q.chunks[blockIdx.x].block;
        lo=q.chunks[blockIdx.x].block;hi=min(hi,lo+q.width);
    }
    // Compensated partial sums for the correction RHS. Reduce the high
    // and low parts together. The denominator uses positive FP64 sums.
    double sum=first&&lane==0?g.b[i]:0.,err=0.,norm=fabs(sum);
    for(int j=lo+lane;j<hi;j+=Width){
        double a=-g.a[j],x=g.x[q.ci[j]];
        double p=a*x;double u=sum+p,h=u-sum;
        err+=((sum-(u-h))+(p-h))+fma(a,x,-p);
        sum=u;norm+=fabs(p);
    }
    unsigned mask=wide?FULL:0xffu<<(threadIdx.x&24);
    #pragma unroll
    for(int d=(wide?16:Width/2);d;d>>=1){
        double r=__shfl_down_sync(mask,sum,d,wide?32:Width);
        double u=sum+r,h=u-sum;
        err+=__shfl_down_sync(mask,err,d,wide?32:Width)+((sum-(u-h))+(r-h));
        sum=u;norm+=__shfl_down_sync(mask,norm,d,wide?32:Width);
    }
    if(wide){
        __shared__ double partial[3][32];
        if(!(lane&31)){
            partial[0][lane>>5]=sum;partial[1][lane>>5]=err;partial[2][lane>>5]=norm;
        }
        __syncthreads();
        if(lane>=32)return;
        sum=lane<Width/32?partial[0][lane]:0.;err=lane<Width/32?partial[1][lane]:0.;
        norm=lane<Width/32?partial[2][lane]:0.;
        #pragma unroll
        for(int d=16;d;d>>=1){
            double r=__shfl_down_sync(FULL,sum,d);
            double u=sum+r,h=u-sum;
            err+=__shfl_down_sync(FULL,err,d)+((sum-(u-h))+(r-h));
            sum=u;norm+=__shfl_down_sync(FULL,norm,d);
        }
    }
    if(!lane){
        if(SPLIT)q.partial[blockIdx.x]={sum,err,norm};
        else writeResidual(g,q,i,sum+err,norm);
    }
}
// Combine each long row with its compensation term. Summing just the
// rounded partials can erase the very residual used for refinement.
__global__ void mergeResidual(Context g,Quality q,int count){
    TRACK_CTA();
    int lane=threadIdx.x&31,i=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(i>=count)return;
    double sum=0.,err=0.,norm=0.;
    for(int j=q.begin[i]+lane;j<q.begin[i+1];j+=32){
        Partial p=q.partial[j];double u=sum+p.sum,h=u-sum;
        err+=p.error+((sum-(u-h))+(p.sum-h));sum=u;norm+=p.norm;
    }
    #pragma unroll
    for(int d=16;d;d>>=1){
        double r=__shfl_down_sync(FULL,sum,d),u=sum+r,h=u-sum;
        err+=__shfl_down_sync(FULL,err,d)+((sum-(u-h))+(r-h));sum=u;
        norm+=__shfl_down_sync(FULL,norm,d);
    }
    if(!lane)writeResidual(g,q,q.wide[i],sum+err,norm);
}
__global__ void resetResidual(Context g,Quality q){
    TRACK_CTA();
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i<g.n){
        double d=g.norm[i];
        g.mat[g.nnz+i]=q.res[g.p[i]]*(d>0.?1./d:1.);
    }
}
// Each warp owns at most 256 target rows. D is still available in g.mat.
// Reread only D, folded W, A_RS and the correction, never re-form A_RT.
__global__ void solveResidual(Context g,Quality q,int first,int stop){
    TRACK_CTA();
    int lane=threadIdx.x&31,i=first+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i>=stop)return;
    Tile t=q.jobs[i];Node z=g.nodes[t.node];
    int end=min(z.m,t.block+256);
    if(z.s==1){
        double v=g.mat[g.nnz+z.start]/getValue(g,g.diag[z.diag]);
        if(!lane&&!t.block)g.out[z.out+z.w-1]=v;
        for(int j=t.block+lane;j<end;j+=32)
            send(g,g.nnz+g.rows[z.ri+j],v*getValue(g,g.li[z.left+j]));
        return;
    }
    double a[16];
    #pragma unroll
    for(int j=0;j<16;j++){
        if(lane<16)a[j]=lane>=z.s||j>=z.s?double(lane==j):getValue(g,g.diag[z.diag+lane*16+j]);
        else a[j]=j<z.s?g.mat[g.nnz+z.start+j]:0.;
    }
    #pragma unroll
    for(int k=0;k<16;k++){
        double pivot=__shfl_sync(FULL,a[k],k);
        double v=a[k]*__drcp_rn(pivot);
        #pragma unroll
        for(int j=0;j<16;j++)if(j!=k)a[j]=fma(-__shfl_sync(FULL,a[j],k),v,a[j]);
        a[k]=v;
    }
    #pragma unroll
    for(int k=0;k<16;k++){
        a[k]=__shfl_sync(FULL,a[k],16);
        if(!lane&&!t.block)g.out[z.out+16*(z.w-1)+k]=a[k];
    }
    for(int j=t.block+lane;j<end;j+=32){
        double v=0.;
        #pragma unroll
        for(int k=0;k<16;k++)v=fma(g.left[z.left+16*j+k],a[k],v);
        send(g,g.nnz+g.rows[z.ri+j],v);
    }
}
__global__ void finishCorrection(Context g,Quality q){
    TRACK_CTA();
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i<g.n)g.x[i]+=q.delta[i];
}
