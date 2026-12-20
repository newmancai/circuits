#pragma once
// If the entire stored row consists of a single coefficient, this zero
// follows from the actual equation. Re-test both A and b every replay.
__global__ void restoreForcedZeros(Context g,Quality q,const Tile* list,int count){
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=count)return;
    Tile t=list[i];
    if(g.b[t.node]==0.&&g.a[t.block]!=0.)g.x[q.ci[t.block]]=0.;
}
// Form at most 16x16 inverse blocks when a correction is requested.
// Only the correction preconditioner uses this cache. The main solve
// retains the original D^{-1}[B|b] panel action and FP64 guard.
__global__ void diagCache(Context g,const int* jobs,int count,double *inv){
    int pos=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(pos>=count)return;
    Node z=g.nodes[jobs[pos]];
    int lane=threadIdx.x&31;
    double a[16];
    #pragma unroll
    for(int j=0;j<16;j++){
        if(lane<16)a[j]=lane>=z.s||j>=z.s?double(lane==j):getValue(g,g.diag[z.diag+lane*16+j]);
        else a[j]=double(lane==16+j);
    }
    #pragma unroll
    for(int k=0;k<16;k++){
        double d=__shfl_sync(FULL,a[k],k);
        double v=a[k]*__drcp_rn(d);
        #pragma unroll
        for(int j=0;j<16;j++)if(j!=k)a[j]=fma(-v,__shfl_sync(FULL,a[j],k),a[j]);
        a[k]=v;
    }
    if(lane>=16){
        #pragma unroll
        for(int i=0;i<16;i++)inv[z.diag+(lane-16)*16+i]=a[i];
    }
}
__global__ void correctionBatch(Context g,Quality q,int first,int stop,const double *inv){
    int i=first+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i>=stop)return;
    int lane=threadIdx.x&31;
    Tile t=q.jobs[i];Node z=g.nodes[t.node];int end=min(z.m,t.block+256);
    if(z.s==1){
        double v=g.mat[g.nnz+z.start]/getValue(g,g.diag[z.diag]);
        if(!lane&&!t.block)g.out[z.out+z.w-1]=v;
        for(int j=t.block+lane;j<end;j+=32)
            send(g,g.nnz+g.rows[z.ri+j],v*getValue(g,g.li[z.left+j]));
        return;
    }
    double part=0.;
    #pragma unroll
    for(int k=0;k<8;k++){
        int j=(lane>>4)*8+k;
        double b=j<z.s?g.mat[g.nnz+z.start+j]:0.;
        part=fma(inv[z.diag+j*16+(lane&15)],b,part);
    }
    double value=part+__shfl_xor_sync(FULL,part,16);
    if(lane<16&&!t.block){
        if(!isfinite(value))atomicCAS(g.fail,0,-2);
        g.out[z.out+16*(z.w-1)+lane]=value;
    }
    double v[16];
    #pragma unroll
    for(int j=0;j<16;j++)v[j]=__shfl_sync(FULL,value,j);
    for(int j=t.block+lane;j<end;j+=32){
        double sum=0.;
        #pragma unroll
        for(int k=0;k<16;k++)sum=fma(g.left[z.left+16*j+k],v[k],sum);
        send(g,g.nnz+g.rows[z.ri+j],sum);
    }
}
