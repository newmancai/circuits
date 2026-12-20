#pragma once
// Exclusive level: no two tasks update the same matrix entry. Use native
// sm_90 FP64 fragments in registers, one 16x16 output per warp.
// PTX 9.7.16.5.8: group = lane/4, k = lane%4 + 4*t.
__device__ __forceinline__ void mma16x8(double *d,const double *a,const double *b){
#if defined(__CUDA_ARCH__) && __CUDA_ARCH__ >= 900
    asm volatile(
      "mma.sync.aligned.m16n8k16.row.col.f64.f64.f64.f64.rn "
      "{%0,%1,%2,%3}, {%4,%5,%6,%7,%8,%9,%10,%11},"
      "{%12,%13,%14,%15}, {%0,%1,%2,%3};\n"
      : "+d"(d[0]),"+d"(d[1]),"+d"(d[2]),"+d"(d[3])
      : "d"(a[0]),"d"(a[1]),"d"(a[2]),"d"(a[3]),"d"(a[4]),"d"(a[5]),"d"(a[6]),"d"(a[7]),
        "d"(b[0]),"d"(b[1]),"d"(b[2]),"d"(b[3]));
#endif
}
template<bool WRITE> __device__ __forceinline__ void mmaUpdate(Context g,Node z,int id){
    int w=(z.w+15)>>4;
    int y=(id/w)*16,x=(id%w)*16;
    int lane=threadIdx.x&31,group=lane>>2,t=lane&3;
    double l[8];
    #pragma unroll
    for(int k=0;k<4;k++){
        #pragma unroll
        for(int j=0;j<2;j++){
            int i=y+group+8*j;
            l[2*k+j]=i<z.m?g.left[z.left+i*16+4*k+t]:0.;
        }
    }
    #pragma unroll
    for(int h=0;h<2;h++){
        double u[4],d[4]={0.,0.,0.,0.};
        int c=x+group+h*8;
        #pragma unroll
        for(int k=0;k<4;k++)u[k]=c<z.w?g.out[z.out+c*16+k*4+t]:0.;
        mma16x8(d,l,u);
        #pragma unroll
        for(int j=0;j<4;j++){
            int row=y+group+(j/2)*8,col=x+8*h+t*2+(j&1);
            if(row<z.m&&col<z.w){
                int dst=targetIndex(g,z,row,col);
                if(WRITE){
                    if(dst>=0)g.mat[dst]-=d[j];
                }else send(g,dst,d[j]);
            }
        }
    }
}
template<bool WRITE> __global__ void singleUpdate(Context g,Node z,int total){
    TRACK_CTA();
    int id=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(id<total)mmaUpdate<WRITE>(g,z,id);
}
// Independent pivots may contribute to the same output. Preserve atomics.
__global__ void groupUpdate(Context g,int first,int last){
    TRACK_CTA();
    int i=first+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i>=last)return;
    Tile t=g.tiles[i];
    Node z=g.nodes[t.node];
    if(z.s>1)mmaUpdate<false>(g,z,t.block);
    else {
        for(int j=t.block+(threadIdx.x&31);j<min(t.block+256,z.m*z.w);j+=32){
            int row=j/z.w,col=j-row*z.w;
            send(g,g.dst[mapBase(z.scatter)+j],getValue(g,g.li[z.left+row])*g.out[z.out+col]);
        }
    }
}
// Four adjacent outputs of a solved block per CTA. Adjacent threads
// read four consecutive FP64 values; reduction is per output row.
template<int NT> __device__ __forceinline__ void fourBack(Context g,Node z,int offset){
    int lane=threadIdx.x&31,warp=threadIdx.x>>5;
    int r=lane&3,i=offset+r;
    int count=z.w-1;
    double sum=0.;
    if(i<z.s){
        for(int j=threadIdx.x/4;j<count;j+=NT/4)
            sum=fma(g.out[z.out+j*16+i],g.x[g.cols[z.ci+j]],sum);
    }
    #pragma unroll
    for(int off=16;off>=4;off>>=1)sum+=__shfl_down_sync(FULL,sum,off);
    __shared__ double parts[NT/32][4];
    if(lane<4)parts[warp][r]=sum;
    __syncthreads();
    if(threadIdx.x<4&&i<z.s){
        sum=parts[0][r];
        #pragma unroll
        for(int w=1;w<NT/32;w++)sum+=parts[w][r];
        double x=g.out[z.out+count*16+i]-sum;
        if(!isfinite(x))atomicCAS(g.fail,0,-1);
        g.x[g.q[z.start+i]]=x;
    }
}
template<int NT> __global__ void singleBack(Context g,Node z){
    TRACK_CTA();
    fourBack<NT>(g,z,blockIdx.x*4);
}
__global__ void groupBack(Context g,int first){
    TRACK_CTA();
    Node z=g.nodes[g.order[first+(blockIdx.x>>2)]];
    fourBack<256>(g,z,(blockIdx.x&3)*4);
}
