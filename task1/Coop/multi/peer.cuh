#pragma once
// One matrix, one CUDA graph spanning several GPUs. Inputs, factors, solution
// and residual stay on the root GPU. Each peer owns a disjoint set of warps.
// Only the write targets of different pivots can overlap.
__device__ __forceinline__ void peerSend(Context g,int at,double x){
    if(at>=0 && x!=0.) atomicAdd_system(g.mat+at,-x);
}
#include "peer_inner.cuh"
template<int TYPE> __global__ void peerPart(Context g,Node single,int first,int last){
    int i=first+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i>=last)return;
    if constexpr(TYPE==1){peerMma<true>(g,single,i);}
    else if constexpr(TYPE==2){peerMma<false>(g,single,i);}
    else {
        Tile t=g.tiles[i];
        Node z=g.nodes[t.node];
        if(z.s>1)peerMma<false>(g,z,t.block);
        else for(int j=t.block+(threadIdx.x&31);j<min(t.block+256,z.m*z.w);j+=32){
            int r=j/z.w,c=j-r*z.w;
            peerSend(g,g.dst[mapBase(z.scatter)+j],getValue(g,g.li[z.left+r])*g.out[z.out+c]);
        }
    }
}
struct Peers {
    struct Worker {
        Context g{};
        cudaStream_t stream=nullptr;
        cudaEvent_t ready=nullptr;
        vector<void*> owned;
        template<class T> T *copy(const T *p,size_t n){
            if(!p||!n)return nullptr;
            T *v;OK(cudaMalloc(&v,n*sizeof(T)));owned.push_back(v);
            int dev;OK(cudaGetDevice(&dev));
            OK(cudaMemcpyPeer(v,dev,p,0,n*sizeof(T)));return v;
        }
    };
    int nr=1,threshold=0,share=0,method=0,skip=0;
    cudaEvent_t start=nullptr;
    Worker w[8];
    void init(Context g,const Plan &p,cudaStream_t stream){
        nr=tune("PEERS",1);threshold=tune("MIN_TILES",2048);share=tune("REMOTE_PCT",100-100/max(nr,1));
        method=tune("REPLICA",1);skip=tune("SPLIT",0);
        int ng;OK(cudaGetDeviceCount(&ng));
        require(nr>=1&&nr<=min(ng,8)&&threshold>0&&share>=0&&share<100,"peers configuration");
        w[0].g=g;w[0].stream=stream;
        if(nr>1)OK(cudaEventCreateWithFlags(&start,cudaEventDisableTiming));
        for(int i=1;i<nr;i++){
            OK(cudaSetDevice(i));
            int can=0,atom=0;
            OK(cudaDeviceCanAccessPeer(&can,i,0));OK(cudaDeviceGetP2PAttribute(&atom,cudaDevP2PAttrNativeAtomicSupported,i,0));
            require(can&&atom,"requires P2P native atomics");
            auto err=cudaDeviceEnablePeerAccess(0,0);
            if(err==cudaErrorPeerAccessAlreadyEnabled)cudaGetLastError();else OK(err);
            Worker &u=w[i];
            OK(cudaStreamCreateWithFlags(&u.stream,cudaStreamNonBlocking));
            OK(cudaEventCreateWithFlags(&u.ready,cudaEventDisableTiming));
            u.g=g;
            if(method){
                u.g.tiles=u.copy(g.tiles,p.tiles.size());
                u.g.nodes=u.copy(g.nodes,p.nodes.size());
                u.g.dst=u.copy(g.dst,p.deviceMap?size_t(p.ntarget):p.dst.size());
                u.g.rows=u.copy(g.rows,p.rows.size());
                u.g.li=u.copy(g.li,p.li.size());
                u.g.rp=u.copy(g.rp,size_t(p.n)+1);
                u.g.mapCols=u.copy(g.mapCols,p.cols.size());
            }
            OK(cudaDeviceSynchronize());
        }
        OK(cudaSetDevice(0));
        int cut=0,solo=0;long long off=0,all=0,offblock=0;
        for(auto b:p.batches){
            bool one=b.finish==b.begin+1&&p.nodes[p.order[b.begin]].s>1;
            int n=b.last-b.tiles,t=remote(n,one);
            cut+=t>0;solo+=(one&&t>0);off+=t;all+=n;
            for(int i=b.last-t;i<b.last;i++)offblock+=p.nodes[p.tiles[i].node].s>1;
        }
        printf("peers count=%d limit=%d pct=%d replica=%d mode=%d cuts=%d single=%d off=%lld of=%lld blocks=%lld\n",
               nr,threshold,share,method,skip,cut,solo,off,all,offblock);
    }
    int remote(int n,bool one) const {
        if(nr<2||n<threshold||(skip==1&&!one)||(skip==2&&one))return 0;
        int amount=int(1LL*n*share/100);return amount>=nr-1?amount:0;
    }
    bool submit(const Batch& b,Node z,bool atom){
        bool one=b.finish==b.begin+1&&z.s>1;
        int n=b.last-b.tiles,part=remote(n,one);if(!part)return false;
        OK(cudaEventRecord(start,w[0].stream));
        auto run=[&](int i,int a,int e){
            Worker& u=w[i];
            int blocks=(e-a+3)/4;
            if(!one)peerPart<0><<<blocks,128,0,u.stream>>>(u.g,z,b.tiles+a,b.tiles+e);
            else if(atom)peerPart<2><<<blocks,128,0,u.stream>>>(u.g,z,a,e);
            else peerPart<1><<<blocks,128,0,u.stream>>>(u.g,z,a,e);
        };
        run(0,0,n-part);
        for(int i=1;i<nr;i++){
            OK(cudaSetDevice(i));
            OK(cudaStreamWaitEvent(w[i].stream,start,0));
            run(i,n-part+int(1LL*part*(i-1)/(nr-1)),n-part+int(1LL*part*i/(nr-1)));
            OK(cudaEventRecord(w[i].ready,w[i].stream));
        }
        OK(cudaSetDevice(0));
        for(int i=1;i<nr;i++)OK(cudaStreamWaitEvent(w[0].stream,w[i].ready,0));
        return true;
    }
    ~Peers(){
        if(start)cudaEventDestroy(start);
        for(int i=1;i<nr;i++){
            cudaSetDevice(i);
            for(void* p:w[i].owned)cudaFree(p);
            cudaEventDestroy(w[i].ready);cudaStreamDestroy(w[i].stream);
        }
        cudaSetDevice(0);
    }
};
