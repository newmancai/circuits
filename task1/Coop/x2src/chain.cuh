#pragma once
#include <cooperative_groups.h>
// A single portable Hopper thread block cluster owns the dependent
// suffix of the upper solve. No spin waiting or SM affinity assumption.
// All 4 CTAs hit every barrier, including the partial last block.
__global__ void __cluster_dims__(4,1,1) tailCluster(Context g,const Node *chain,int size){
    auto cluster=cooperative_groups::this_cluster();
    for(int k=0;k<size;k++){
        Node z=chain[k];
        fourBack<256>(g,z,blockIdx.x*4);
        cluster.sync();
    }
}
// Variant with up to eight column groups. Each CTA reduces two outputs.
// Left-to-right order is retained for each lane's accumulation.
__global__ void __cluster_dims__(8,1,1) pairCluster(Context g,const Node *chain,int size){
    auto cluster=cooperative_groups::this_cluster();
    int lane=threadIdx.x&31,warp=threadIdx.x>>5;
    int col=threadIdx.x&1,offset=blockIdx.x*2+col;
    __shared__ double parts[8][2];
    for(int k=0;k<size;k++){
        Node z=chain[k];
        int count=z.w-1;
        double v=0.;
        if(offset<z.s){
            #pragma unroll 4
            for(int j=threadIdx.x/2;j<count;j+=128)
                v=fma(g.out[z.out+16*j+offset],g.x[g.cols[z.ci+j]],v);
        }
        #pragma unroll
        for(int j=16;j>=2;j>>=1)v+=__shfl_down_sync(FULL,v,j);
        if(lane<2)parts[warp][col]=v;
        __syncthreads();
        if(threadIdx.x<2&&offset<z.s){
            v=parts[0][col];
            #pragma unroll
            for(int h=1;h<8;h++)v+=parts[h][col];
            double x=g.out[z.out+count*16+offset]-v;
            if(!isfinite(x))atomicCAS(g.fail,0,-1);
            g.x[g.q[z.start+offset]]=x;
        }
        cluster.sync();
    }
}
