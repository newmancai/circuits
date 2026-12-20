#pragma once
#include <cuda_runtime.h>
#include <mma.h>
#include "layout.h"
#include "sm_trace.cuh"
using namespace nvcuda;
#define FULL 0xffffffffu
// Once per fixed sparsity plan. Destination CSR is sorted and immutable.
__global__ void buildMap(Context g,const Tile *jobs,const int *columns){
    Tile task=jobs[blockIdx.x];Node z=g.nodes[task.node];
    int end=min(z.m*z.w,task.block+1024);
    for(int i=task.block+threadIdx.x;i<end;i+=blockDim.x){
        int r=i/z.w,c=i-r*z.w;
        int row=g.rows[z.ri+r],key=columns[z.ci+c];
        int dst=-1;
        if(key==g.n)dst=g.nnz+row;
        else{
            int lo=g.rp[row],hi=g.rp[row+1],stop=hi;
            while(lo<hi){
                int mid=lo+((hi-lo)>>1);
                if(g.col[mid]<key)lo=mid+1;else hi=mid;
            }
            if(lo<stop&&g.col[lo]==key)dst=lo;
        }
        g.dst[mapBase(z.scatter)+i]=dst;
    }
}
__device__ __forceinline__ double getValue(Context g,int z){return z>=0?g.mat[z]:0.;}
__device__ __forceinline__ void send(Context g,int z,double v){
    if(z>=0&&v!=0.)atomicAdd(g.mat+z,-v);
}
__device__ __forceinline__ int targetIndex(Context g,const Node&z,int i,int j){
    if(z.scatter!=-1)return g.dst[mapBase(z.scatter)+i*z.w+j];
    int r=g.rows[z.ri+i],c=g.mapCols[z.ci+j];
    return c==g.n?g.nnz+r:g.rp[r+1]-g.n+c;
}
__global__ void loadInput(Context g){
    TRACK_CTA();
    int lane=threadIdx.x&31,i=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(i>=g.n)return;
    int lo=g.rp[i],end=g.rp[i+1];double mx=0;
    for(int j=lo+lane;j<end;j+=32){
        int s=g.source[j];if(s>=0)mx=fmax(mx,fabs(g.a[s]));
    }
    for(int k=16;k;k>>=1)mx=fmax(mx,__shfl_xor_sync(FULL,mx,k));
    double inv=mx>0.?1./mx:1.;
    for(int j=lo+lane;j<end;j+=32){
        int s=g.source[j];g.mat[j]=s<0?0.:g.a[s]*inv;
    }
    if(!lane)g.mat[g.nnz+i]=g.b[g.p[i]]*inv;
}
// A high-degree row must not serialize scaling. Use positive double bit order for the max.
__global__ void segmentNorm(Context g,int count){
    TRACK_CTA();
    int j=(blockDim.x*blockIdx.x+threadIdx.x)>>5;
    if(j>=count)return;
    Tile t=g.normJobs[j];int lane=threadIdx.x&31;
    double mx=0.;
    int end=min(t.block+256,g.rp[t.node+1]);
    for(int k=t.block+lane;k<end;k+=32){
        int a=g.source[k];if(a>=0)mx=fmax(mx,fabs(g.a[a]));
    }
    for(int shift=16;shift;shift>>=1)mx=fmax(mx,__shfl_down_sync(FULL,mx,shift));
    if(!lane){
        if(g.rp[t.node+1]-g.rp[t.node]<=256)g.norm[t.node]=mx;
        else atomicMax((unsigned long long*)(g.norm+t.node),(unsigned long long)__double_as_longlong(mx));
    }
}
__global__ void flatInput(Context g){
    TRACK_CTA();
    int k=threadIdx.x+blockIdx.x*blockDim.x;
    if(k>=g.nnz+g.n)return;
    int i=k>=g.nnz?k-g.nnz:g.slotRow[k];
    double v;
    if(k>=g.nnz)v=g.b[g.p[i]];
    else {int a=g.source[k];v=a<0?0.:g.a[a];}
    double norm=g.norm[i];
    g.mat[k]=v*(norm>0.?1./norm:1.);
}
// For S>1, lanes 0..15 factor D by Crout LU. L includes the diagonal.
// Lanes 16..31 solve up to 16 columns of W=D^{-1}[A_ST | rhs] in registers.
// This represents block LU with a unit block diagonal for U. No explicit inverse.
template<bool DIRECT,bool DEFER=false> __global__ void panel(Context g,int start,int stop){
    TRACK_CTA();
    int job=start+((blockDim.x*blockIdx.x+threadIdx.x)>>5);
    if(job>=stop)return;
    Tile t=g.panels[job];Node z=g.nodes[t.node];
    int lane=threadIdx.x&31;
    if(z.s==1){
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
        return;
    }
    int b=t.block;
    for(int j=lane;j<256 && b+(j>>4)<z.m;j+=32){
        int idx=z.left+b*16+j;g.left[idx]=getValue(g,g.li[idx]);
    }
    if(b>=z.w)return;
    const int col=b+lane-16;double a[16];
    #pragma unroll
    for(int i=0;i<16;i++){
        if(lane<16)a[i]=lane>=z.s||i>=z.s?double(lane==i):getValue(g,g.diag[z.diag+lane*16+i]);
        else a[i]=col<z.w?getValue(g,g.ui[z.out+col*16+i]):0.;
    }
    int invalid=0;
    #pragma unroll
    for(int k=0;k<16;k++){
        double d=__shfl_sync(FULL,a[k],k);
        if(DEFER){
            if(!isfinite(d)||!(fabs(d)>1.e-30))invalid|=1<<k;
        }else if(!isfinite(d)||fabs(d)<=1.e-30){
            if(!lane)atomicCAS(g.fail,0,z.start+k+1);d=1.;
        }
        if(DIRECT){
            // Eliminate above and below in a single register sweep. Pivot k's
            // column is dead after this step, so the update needs no lane predicate.
            double v=a[k]*__drcp_rn(d);
            #pragma unroll
            for(int i=0;i<16;i++)if(i!=k){
                double l=__shfl_sync(FULL,a[i],k);
                a[i]=fma(-l,v,a[i]);
            }
            a[k]=v;
        }else{
            double v=a[k]/d;
            if(lane>k)a[k]=v;
            #pragma unroll
            for(int i=k+1;i<16;i++){
                double l=__shfl_sync(FULL,a[i],k);
                if(lane>k)a[i]=fma(-l,v,a[i]);
            }
        }
    }
    if(DEFER&&!lane&&invalid)atomicCAS(g.fail,0,z.start+__ffs(invalid));
    if(!DIRECT){
    #pragma unroll
    for(int k=15;k>0;k--){
        #pragma unroll
        for(int i=0;i<k;i++){
            double u=__shfl_sync(FULL,a[i],k);
            if(lane>=16)a[i]=fma(-u,a[k],a[i]);
        }
    }
    }
    // transpose the RHS lanes through shared scratch for contiguous stores
    __shared__ double scratch[4][16][17];
    int w=threadIdx.x>>5;
    if(lane>=16){
        #pragma unroll
        for(int i=0;i<16;i++)scratch[w][i][lane-16]=a[i];
    }
    __syncwarp();
    for(int j=lane;j<256&&b+(j>>4)<z.w;j+=32)
        g.out[z.out+16*b+j]=scratch[w][j&15][j>>4];
}
__global__ void updates(Context g,int start,int stop){
    TRACK_CTA();
    int job=start+((blockDim.x*blockIdx.x+threadIdx.x)>>5);
    if(job>=stop)return;
    Tile t=g.tiles[job];Node z=g.nodes[t.node];int lane=threadIdx.x&31;
    if(z.s==1){
        for(int j=t.block+lane;j<min(t.block+256,z.m*z.w);j+=32){
            int row=j/z.w,col=j-row*z.w;
            send(g,g.dst[mapBase(z.scatter)+j],getValue(g,g.li[z.left+row])*g.out[z.out+col]);
        }
        return;
    }
    int nw=(z.w+15)>>4,y=(t.block/nw)*16,x=(t.block%nw)*16;
    __shared__ __align__(32) double sm[4][3*256];
    double *a=sm[threadIdx.x>>5],*b=a+256,*c=b+256;
    #pragma unroll
    for(int j=lane;j<256;j+=32){
        a[j]=y+(j>>4)<z.m?g.left[z.left+16*y+j]:0.;
        b[j]=x+(j>>4)<z.w?g.out[z.out+16*x+j]:0.;
    }
    __syncwarp();
    #pragma unroll
    for(int i=0;i<2;i++){
        #pragma unroll
        for(int j=0;j<2;j++){
            wmma::fragment<wmma::accumulator,8,8,4,double> acc;
            wmma::fill_fragment(acc,0.);
            #pragma unroll
            for(int k=0;k<16;k+=4){
                wmma::fragment<wmma::matrix_a,8,8,4,double,wmma::row_major> l;
                wmma::fragment<wmma::matrix_b,8,8,4,double,wmma::col_major> u;
                wmma::load_matrix_sync(l,a+128*i+k,16);wmma::load_matrix_sync(u,b+128*j+k,16);
                wmma::mma_sync(acc,l,u,acc);
            }
            wmma::store_matrix_sync(c+128*i+8*j,acc,16,wmma::mem_row_major);
        }
    }
    __syncwarp();
    for(int j=lane;j<256;j+=32){
        int row=y+(j>>4),col=x+(j&15);
        if(row<z.m && col<z.w)send(g,targetIndex(g,z,row,col),c[j]);
    }
}
__device__ __forceinline__ void backNode(Context g,int node){
    int lane=threadIdx.x&31;
    Node z=g.nodes[node];
    int k=z.s>1?16:1;
    for(int i=0;i<z.s;i++){
        double sum=0.;
        for(int j=lane;j<z.w-1;j+=32)sum=fma(g.out[z.out+j*k+i],g.x[g.q[g.cols[z.ci+j]]],sum);
        for(int s=16;s;s>>=1)sum+=__shfl_down_sync(FULL,sum,s);
        if(!lane){
            double x=g.out[z.out+(z.w-1)*k+i]-sum;
            if(!isfinite(x))atomicCAS(g.fail,0,-1);
            g.x[g.q[z.start+i]]=x;
        }
    }
}
__global__ void back(Context g,int lo,int hi){
    TRACK_CTA();
    int i=lo+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i<hi)backNode(g,g.order[i]);
}
// Independent output rows within a solved block. All dependencies use later levels.
__global__ void backRows(Context g,int lo,int hi){
    TRACK_CTA();
    int lane=threadIdx.x&31,job=lo+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(job>=hi)return;
    Tile t=g.backJobs[job];Node z=g.nodes[t.node];
    int k=z.s>1?16:1,i=t.block;
    double sum=0.;
    for(int j=lane;j<z.w-1;j+=32)sum=fma(g.out[z.out+j*k+i],g.x[g.q[g.cols[z.ci+j]]],sum);
    for(int s=16;s;s>>=1)sum+=__shfl_down_sync(FULL,sum,s);
    if(!lane){
        double x=g.out[z.out+(z.w-1)*k+i]-sum;
        if(!isfinite(x))atomicCAS(g.fail,0,-1);
        g.x[g.q[z.start+i]]=x;
    }
}
__global__ void packedBack(Context g,int lo,int hi){
    TRACK_CTA();
    int lane=threadIdx.x&31,job=lo+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(job>=hi)return;
    SolveTask z=g.packed[job];double sum=0.;
    int count=z.width-1;
    for(int j=lane;j<count;j+=32)sum=fma(g.out[z.out+j*z.step],g.x[g.cols[z.ci+j]],sum);
    for(int s=16;s;s>>=1)sum+=__shfl_down_sync(FULL,sum,s);
    if(!lane){
        double x=g.out[z.out+count*z.step]-sum;
        if(!isfinite(x))atomicCAS(g.fail,0,-1);
        g.x[z.target]=x;
    }
}
