#pragma once
// Turn the two column-major index tables for a panel into sixteen aligned
// warp loads. Reserve two immutable slots for structural 0 and padding 1.
struct Refill {
    int start,size,m,w,block,left,out,base;
};
__global__ void compileTiles(Context g,int *map,Refill *flat,int n){
    int i=blockIdx.x;
    if(i>=n)return;
    Refill x=flat[i];
    if(x.base<0)return;
    Tile t=g.panels[i];Node z=g.nodes[t.node];
    int zero=g.nnz+g.n;
    for(int k=threadIdx.x;k<512;k+=blockDim.x){
        int j=k&31,r=k>>5;
        int src=-1;
        if(j<16)src=(j>=z.s||r>=z.s)?zero+int(j==r):g.diag[z.diag+16*j+r];
        else if(j-16+x.block<z.w&&r<z.s)src=g.ui[z.out+(x.block+j-16)*16+r];
        map[x.base+k]=src<0?zero:src;
    }
}
__device__ __forceinline__ void tinyPanel(Context g,Node z,int lane){
    double d=getValue(g,g.diag[z.diag]);
    if(!isfinite(d)||fabs(d)<=1.e-30){if(!lane)atomicCAS(g.fail,0,z.start+1);d=1.;}
    for(int j=lane;j<z.w;j+=32)g.out[z.out+j]=getValue(g,g.ui[z.out+j])/d;
    if(z.m*z.w<=512){
        __syncwarp();
        for(int j=lane;j<z.m*z.w;j+=32){
            int row=j/z.w,col=j-row*z.w;
            send(g,g.dst[mapBase(z.scatter)+j],getValue(g,g.li[z.left+row])*g.out[z.out+col]);
        }
    }
}
template<bool MIXED,bool FAST>
__global__ void gatherPanel(Context g,const Refill *__restrict__ flat,const int *__restrict__ map,int first,int last){
    TRACK_CTA();
    int job=first+((blockDim.x*blockIdx.x+threadIdx.x)>>5);
    if(job>=last)return;
    int lane=threadIdx.x&31,warp=threadIdx.x>>5;
    Refill z=flat[job];
    if(MIXED&&z.size==1){tinyPanel(g,g.nodes[g.panels[job].node],lane);return;}
    int b=z.block;
    for(int j=lane;j<256&&b+(j>>4)<z.m;j+=32){
        int addr=z.left+b*16+j;
        g.left[addr]=getValue(g,g.li[addr]);
    }
    if(b>=z.w)return;
    double a[16];
    #pragma unroll
    for(int j=0;j<16;j++)a[j]=g.mat[map[z.base+j*32+lane]];
    int bad=0;
    #pragma unroll
    for(int k=0;k<16;k++){
        double d=__shfl_sync(FULL,a[k],k);
        double inv=FAST?refinedInverse(d):__drcp_rn(d);
        if(!(fabs(d)>1.e-30)||!isfinite(d)||!isfinite(inv))bad|=1<<k;
        double v=a[k]*inv;
        #pragma unroll
        for(int j=0;j<16;j++)if(j!=k){
            double l=__shfl_sync(FULL,a[j],k);
            a[j]=fma(-v,l,a[j]);
        }
        a[k]=v;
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
