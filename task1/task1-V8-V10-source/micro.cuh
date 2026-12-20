#pragma once
#include <cublas_v2.h>
// Standalone, identical FP64 device operands for two comparisons.
// Dense output versus dense output. Fused sparse update versus DGEMM +
// evacuation into the actual sparse destination. No dense inverse.
__global__ void dense16(const double *a,const double *b,double *out,int m,int n,int tiles){
    int id=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(id>=tiles)return;
    int width=(n+15)>>4,y=id/width*16,x=id%width*16;
    int lane=threadIdx.x&31,group=lane>>2,t=lane&3;
    double l[8];
    #pragma unroll
    for(int k=0;k<4;k++){
        #pragma unroll
        for(int h=0;h<2;h++){
            int i=y+group+8*h;
            l[2*k+h]=i<m?a[i*16+4*k+t]:0.;
        }
    }
    #pragma unroll
    for(int h=0;h<2;h++){
        double u[4],d[4]={};
        int c=x+group+8*h;
        #pragma unroll
        for(int k=0;k<4;k++)u[k]=c<n?b[c*16+4*k+t]:0.;
        mma16x8(d,l,u);
        #pragma unroll
        for(int q=0;q<4;q++){
            int row=y+group+(q>>1)*8,col=x+8*h+t*2+(q&1);
            if(row<m&&col<n)out[row*n+col]=d[q];
        }
    }
}
__global__ void copyProduct(Context g,Node z,const double *value){
    int t=blockIdx.x*blockDim.x+threadIdx.x;
    if(t>=z.m*z.w)return;
    int r=t/z.w;
    send(g,targetIndex(g,z,r,t-r*z.w),value[t]);
}
template<class Op>
static double graphTime(cudaStream_t stream,Op op){
    const int depth=32;
    for(int i=0;i<3;i++)op();
    OK(cudaStreamSynchronize(stream));
    cudaGraph_t graph;cudaGraphExec_t exec;
    OK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
    for(int i=0;i<depth;i++)op();
    OK(cudaStreamEndCapture(stream,&graph));
    OK(cudaGraphInstantiate(&exec,graph,0ULL));OK(cudaGraphDestroy(graph));
    cudaEvent_t a,b;OK(cudaEventCreate(&a));OK(cudaEventCreate(&b));
    double time[11];
    OK(cudaGraphLaunch(exec,stream));OK(cudaStreamSynchronize(stream));
    for(int j=0;j<11;j++){
        OK(cudaEventRecord(a,stream));
        OK(cudaGraphLaunch(exec,stream));
        OK(cudaEventRecord(b,stream));OK(cudaEventSynchronize(b));
        float milliseconds;OK(cudaEventElapsedTime(&milliseconds,a,b));
        time[j]=milliseconds*1000./depth;
    }
    OK(cudaEventDestroy(a));OK(cudaEventDestroy(b));OK(cudaGraphExecDestroy(exec));
    sort(time,time+11);
    return time[5];
}
static void comparePanels(Engine&engine){
    auto &plan=*engine.h;Context g=engine.g;cudaStream_t stream=engine.stream;
    cublasHandle_t lib;OK(cublasCreate(&lib));OK(cublasSetStream(lib,stream));
    int version;OK(cublasGetVersion(lib,&version));
    vector<Node> choices;
    for(auto &b:plan.batches)if(b.finish==b.begin+1){
        Node z=plan.nodes[plan.order[b.begin]];
        if(z.s==16&&min(z.m,z.w)>=64&&int64_t(z.m)*z.w<=8000000)choices.push_back(z);
    }
    require(!choices.empty(),"need a full panel");
    sort(choices.begin(),choices.end(),[](Node a,Node b){return a.m*a.w<b.m*b.w;});
    printf("micro library=%d eligible=%zu\n",version,choices.size());
    g.mat=engine.alloc<double>(g.nnz+g.n); // leave actual factor contents unchanged
    double *dev=engine.alloc<double>(choices.back().m*choices.back().w);
    for(int quantile=0;quantile<=4;quantile++){
        Node z=choices[(choices.size()-1)*quantile/4];
        int m=z.m,n=z.w,area=m*n,tiles=((m+15)/16)*((n+15)/16);
        double *a=g.left+z.left,*b=g.out+z.out,alpha=1.,beta=0.;
        auto dense=[&](){dense16<<<(tiles+3)/4,128,0,stream>>>(a,b,dev,m,n,tiles);};
        auto blas=[&](){
            // Row-major C(m,n) viewed as column-major C^T(n,m).
            OK(cublasDgemm(lib,CUBLAS_OP_T,CUBLAS_OP_N,n,m,16,&alpha,b,16,a,16,&beta,dev,n));
        };
        auto fused=[&](){singleUpdate<false><<<(tiles+3)/4,128,0,stream>>>(g,z,tiles);};
        auto separate=[&](){blas();copyProduct<<<(area+255)/256,256,0,stream>>>(g,z,dev);};
        vector<double> left(16*m),right(16*n),x(area),y(area),tmp(g.nnz+g.n),sx(area),sy(area);
        vector<int> dst(area,-1);
        auto read=[&](auto &v,const auto *in){OK(cudaStreamSynchronize(stream));OK(cudaMemcpy(v.data(),in,v.size()*sizeof(v[0]),cudaMemcpyDeviceToHost));};
        read(left,a);read(right,b);
        if(z.scatter==-1){
            for(int t=0;t<area;t++){
                int row=plan.rows[z.ri+t/n],c=plan.cols[z.ci+t%n];
                dst[t]=c==g.n?g.nnz+row:plan.rp[row+1]-g.n+c;
            }
        }else read(dst,g.dst+mapBase(z.scatter));
        dense();read(x,dev);blas();read(y,dev);
        OK(cudaMemsetAsync(g.mat,0,8*tmp.size(),stream));fused();read(tmp,g.mat);
        for(int i=0;i<area;i++)if(dst[i]>=0)sx[i]=tmp[dst[i]];
        OK(cudaMemsetAsync(g.mat,0,8*tmp.size(),stream));separate();read(tmp,g.mat);
        for(int i=0;i<area;i++)if(dst[i]>=0)sy[i]=tmp[dst[i]];
        int valid=0;double worst=0.;
        for(int k=0;k<area;k++){
            long double sum=0.,absum=0.;
            for(int j=0;j<16;j++){
                long double p=(long double)left[16*(k/n)+j]*right[16*(k%n)+j];
                sum+=p;absum+=fabsl(p);
            }
            auto compare=[&](double d){
                require(isfinite(d),"nonfinite micro output");
                worst=max(worst,double(fabsl(sum-d)/max(absum,1.e-300L)));
            };
            compare(x[k]);compare(y[k]);
            if(dst[k]>=0){valid++;compare(-sx[k]);compare(-sy[k]);}
        }
        require(worst<1.e-12,"micro accuracy");
        double t0,t1,t2,t3;
        if((quantile+tune("ALTERNATE",0))%2){
            t0=graphTime(stream,dense);t1=graphTime(stream,blas);t2=graphTime(stream,fused);t3=graphTime(stream,separate);
        }else{
            t3=graphTime(stream,separate);t2=graphTime(stream,fused);t1=graphTime(stream,blas);t0=graphTime(stream,dense);
        }
        printf("panel_test q=%d level=%d m=%d n=%d k=16 rect=%d destinations=%d error=%.8g native_us=%.6f cublas_us=%.6f fused_us=%.6f separate_us=%.6f\n",
           quantile,z.level,m,n,int(z.scatter==-1),valid,worst,t0,t1,t2,t3);
    }
    OK(cublasDestroy(lib));
}
