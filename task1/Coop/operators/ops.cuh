#pragma once
#include <cublas_v2.h>
extern "C" int cut_one(int,int,int,const double*,const double*,double*,cudaStream_t);
extern "C" int cut_list(int,int,const double*const*,const double*const*,double**,cudaStream_t);
struct Work {
    Node z{};
    int solo=0,first=0,count=0,initial=0,scalars=0;
    size_t base=0;
};
struct OpPtrs {
    Tile *tiles,*singles;
    double **a,**b,**p,*out;
};
__device__ __forceinline__ void coord(Context &g,Work &w,OpPtrs &u,int i,Node &z,int &y,int &x){
    int no=i;
    if(w.solo)z=w.z;
    else{Tile t=u.tiles[w.first+i];z=g.nodes[t.node];no=t.block;}
    int width=(z.w+15)/16;y=no/width*16;x=no%width*16;
}
// Same API contract as both library paths. Each warp really materializes
// 256 doubles for an array tile, including the border. Only logical entries
// count towards useful work and are scattered. Contiguous singletons use MxN.
template<bool ONE> __global__ void raw16(Context g,Work w,OpPtrs u){
    int i=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(i>=w.count)return;
    const double *a,*b;double *p;int rows=16,cols=16,stride=16;
    if constexpr(ONE){
        int width=(w.z.w+15)>>4,y=(i/width)*16,x=i%width*16;
        a=g.left+w.z.left+y*16;b=g.out+w.z.out+x*16;
        p=u.out+w.base+y*w.z.w+x;
        rows=w.z.m-y;cols=w.z.w-x;stride=w.z.w;
    }else{a=u.a[w.first+i];b=u.b[w.first+i];p=u.p[w.first+i];}
    int lane=threadIdx.x&31,r=lane>>2,k=lane&3;
    double l[8];
    #pragma unroll
    for(int h=0;h<4;h++){
        l[2*h]=a[r*16+4*h+k];l[2*h+1]=a[(r+8)*16+4*h+k];
    }
    #pragma unroll
    for(int q=0;q<2;q++){
        double v[4],d[4]={};
        #pragma unroll
        for(int h=0;h<4;h++)v[h]=b[(r+8*q)*16+4*h+k];
        mma16x8(d,l,v);
        #pragma unroll
        for(int h=0;h<4;h++){
            int row=r+(h/2)*8,col=q*8+2*k+(h&1);
            if(!ONE||(row<rows&&col<cols))p[row*stride+col]=d[h];
        }
    }
}
__global__ void place16(Context g,Work w,OpPtrs u){
    int i=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(i>=w.count)return;
    Node z;int y,x;coord(g,w,u,i,z,y,x);
    const double *p=u.out+w.base+(w.solo?y*z.w+x:i*256);
    #pragma unroll
    for(int h=0;h<8;h++){
        int j=(threadIdx.x&31)+h*32,row=j>>4,col=j&15;
        if(row+y<z.m&&col+x<z.w)
            send(g,targetIndex(g,z,row+y,col+x),p[w.solo?row*z.w+col:j]);
    }
}
__global__ void native16(Context g,Work w,OpPtrs u){
    int i=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(i>=w.count)return;
    if(w.solo)mmaUpdate<false>(g,w.z,i);
    else {Tile t=u.tiles[w.first+i];mmaUpdate<false>(g,g.nodes[t.node],t.block);}
}
// Reference computed from the actual L and solved U/RHS fragments, independent
// of the pointer lists, using scalar FP64 FMA. Scale errors by sum |a_k*b_k|
// so cancellation is not confused with a bad product. Validate every entry.
__global__ void validate16(Context g,Work w,OpPtrs u,double* ref,double* mag,unsigned long long *status){
    int i=blockIdx.x;
    Node z;int y,x;coord(g,w,u,i,z,y,x);
    int row=threadIdx.x>>4,col=threadIdx.x&15;
    if(y+row>=z.m||x+col>=z.w)return;
    const double *a=g.left+z.left+(row+y)*16,*b=g.out+z.out+(col+x)*16;
    double v=0.,s=0.;
    #pragma unroll
    for(int j=0;j<16;j++){v=fma(a[j],b[j],v);s=fma(fabs(a[j]),fabs(b[j]),s);}
    double got=u.out[w.base+(w.solo?(row+y)*z.w+col+x:i*256+threadIdx.x)];
    double e=fabs(got-v)/fmax(1e-300,s);
    if(!isfinite(got)||!isfinite(s)||!isfinite(e))e=1.;
    if(e>0.)atomicMax(status,(unsigned long long)__double_as_longlong(e));
    if(ref){
        int to=targetIndex(g,z,row+y,col+x);
        if(to>=0){atomicAdd(ref+to,-v);atomicAdd(mag+to,s);}
    }
}
__global__ void checkSums(int n,const double* actual,const double* ref,const double* mag,unsigned long long* status){
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    double e=0.;
    if(i<n){
        e=fabs(actual[i]-ref[i])/fmax(1e-300,mag[i]);
        if(!isfinite(mag[i])||!isfinite(e))e=1.;
    }
    for(int t=16;t;t>>=1)e=fmax(e,__shfl_down_sync(0xffffffff,e,t));
    if(!(threadIdx.x&31))atomicMax(status,(unsigned long long)__double_as_longlong(e));
}
struct Operators {
    cublasHandle_t handle=nullptr;
    int mode=0;
    vector<Work> work;
    OpPtrs u{};
    cudaStream_t stream;
    Context g{};
    bool enabled=false;
    template<class E> void init(E& engine,Plan& plan){
        mode=tune("OPS",0);require(mode>=0&&mode<=4,"backend");
        enabled=mode||getenv("REPLAY");if(!enabled)return;
        g=engine.g;stream=engine.stream;
        size_t size=0;
        long long logical=0,ops=0,solo=0,padded=0;
        vector<Tile> tiles,scalars;
        vector<double*> a,b,p;
        for(auto batch:plan.batches){
            Work w;
            w.z=plan.nodes[plan.order[batch.begin]];
            w.solo=(batch.finish==batch.begin+1&&w.z.s>1);
            w.first=int(tiles.size());w.initial=int(scalars.size());w.base=size;
            for(int j=batch.begin;j<batch.finish;j++){
                auto z=plan.nodes[plan.order[j]];
                if(z.s==1)continue;
                logical+=1LL*z.m*z.w;ops+=2LL*z.m*z.w*z.s;
            }
            if(w.solo){
                w.count=batch.last-batch.tiles;
                size+=size_t(w.z.m)*w.z.w;solo+=size_t(w.z.m)*w.z.w;
            }else{
                for(int j=batch.tiles;j<batch.last;j++){
                    Tile t=plan.tiles[j];auto z=plan.nodes[t.node];
                    if(z.s==1){scalars.push_back(t);continue;}
                    int width=(z.w+15)/16;
                    tiles.push_back(t);
                    a.push_back(g.left+z.left+256*(t.block/width));
                    b.push_back(g.out+z.out+256*(t.block%width));
                    size+=256;w.count++;
                }
            }
            w.scalars=int(scalars.size())-w.initial;
            padded+=w.count;
            work.push_back(w);
        }
        u.out=engine.template alloc<double>(size);
        u.tiles=engine.put(tiles);u.singles=engine.put(scalars);
        for(const auto&w:work)if(!w.solo)for(int j=0;j<w.count;j++)p.push_back(u.out+w.base+j*256);
        require(p.size()==a.size(),"pointer table");
        u.a=engine.put(a);u.b=engine.put(b);u.p=engine.put(p);
        if(mode==1||getenv("REPLAY")){
            OK(cublasCreate(&handle));OK(cublasSetStream(handle,stream));
            constexpr size_t bytes=32u<<20;
            OK(cublasSetWorkspace(handle,engine.template alloc<char>(bytes),bytes));
            int v=0;OK(cublasGetVersion(handle,&v));printf("cublas version=%d\n",v);
        }
        printf("operator mode=%d levels=%zu tiles=%lld logical=%lld single=%lld useful_flop=%lld produced=%zu scalars=%zu\n",
            mode,work.size(),padded,logical,solo,ops,size,scalars.size());
        // Warm library dispatch before stream capture (included in cold).
        if(mode)for(auto w:work)if(w.count)product(w,mode);
        OK(cudaStreamSynchronize(stream));
    }
    void product(Work w,int backend){
        constexpr double one=1.,zero=0.;
        if(backend==4){
            if(w.solo)raw16<true><<<(w.count+3)/4,128,0,stream>>>(g,w,u);
            else raw16<false><<<(w.count+3)/4,128,0,stream>>>(g,w,u);
        }else if(w.solo){
            auto z=w.z;
            if(backend==1){
                OK(cublasDgemm(handle,CUBLAS_OP_T,CUBLAS_OP_N,z.w,z.m,16,&one,g.out+z.out,16,g.left+z.left,16,&zero,u.out+w.base,z.w));
            }else OK(cut_one(backend==2?32:64,z.m,z.w,g.left+z.left,g.out+z.out,u.out+w.base,stream));
        }else{
            for(int i=0;i<w.count;i+=65535){
                int n=min(65535,w.count-i),k=w.first+i;
                if(backend==1){
                    OK(cublasDgemmBatched(handle,CUBLAS_OP_T,CUBLAS_OP_N,16,16,16,&one,u.b+k,16,u.a+k,16,&zero,u.p+k,16,n));
                }else OK(cut_list(backend==2?16:32,n,u.a+k,u.b+k,u.p+k,stream));
            }
        }
    }
    void dispatch(Context ctx,Work w,int backend,int stage){
        if(!w.count)return;
        if(!backend){native16<<<(w.count+3)/4,128,0,stream>>>(ctx,w,u);return;}
        if(stage!=2)product(w,backend);
        if(stage!=0)place16<<<(w.count+3)/4,128,0,stream>>>(ctx,w,u);
    }
    bool apply(int level){
        if(!mode)return false;
        auto w=work[level];if(!w.count)return false;
        dispatch(g,w,mode,1);
        if(w.scalars){Context c=g;c.tiles=u.singles;groupUpdate<<<(w.scalars+3)/4,128,0,stream>>>(c,w.initial,w.initial+w.scalars);}
        return true;
    }
    #include "replay.inc"
    ~Operators(){if(handle)cublasDestroy(handle);}
};
