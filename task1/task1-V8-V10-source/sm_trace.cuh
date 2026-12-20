#pragma once
// A separate build for observing SM placement, never a timing source.
// Every CTA samples the identifier once. Identifiers need not be consecutive.
#ifdef TRACE_SM
static constexpr int SM_BUCKETS=1024;
__device__ __forceinline__ void markSm(Context g){
    if(!threadIdx.x && g.bins){
        unsigned sm;
        asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
        atomicAdd(g.bins+min(sm,unsigned(SM_BUCKETS-1)),1u);
    }
}
#define TRACK_CTA() markSm(g)
#else
#define TRACK_CTA() ((void)0)
#endif
struct SampledLaunches {
#ifdef TRACE_SM
    struct Record{const char *op;int level;};
    vector<Record> records;
    unsigned *bins=nullptr;
    size_t slots=0;
    bool active=false;
    void init(int depth){
        slots=(size_t(depth)*3+8)*SM_BUCKETS;
        OK(cudaMalloc(&bins,slots*sizeof(unsigned)));
        OK(cudaMemset(bins,0,slots*sizeof(unsigned)));
    }
    void begin(){records.clear();active=true;}
    void mark(Context &g,const char *op,int level=-1){
        if(!active){g.bins=nullptr;return;}
        require((records.size()+1)*SM_BUCKETS<=slots,"sample capacity");
        g.bins=bins+records.size()*SM_BUCKETS;
        records.push_back({op,level});
    }
    void end(Context &g){active=false;g.bins=nullptr;}
    void dump(int seq){
        vector<unsigned> host(records.size()*SM_BUCKETS);
        OK(cudaMemcpy(host.data(),bins,host.size()*sizeof(unsigned),cudaMemcpyDeviceToHost));
        for(int i=0;i<int(records.size());i++){
            int count=0,ctas=0,high=0;long long square=0;
            for(int j=0;j<SM_BUCKETS;j++){
                int seen=host[i*SM_BUCKETS+j];
                if(seen){
                    require(j<SM_BUCKETS-1,"SM ID overflow");
                    count++;ctas+=seen;high=max(high,seen);square+=int64_t(seen)*seen;
                }
            }
            printf("placement run=%d ix=%d op=%s level=%d ctas=%d touched=%d largest=%d square=%lld\n",
                   seq,i,records[i].op,records[i].level,ctas,count,high,square);
        }
        OK(cudaMemset(bins,0,slots*sizeof(unsigned)));
        OK(cudaDeviceSynchronize());
    }
    ~SampledLaunches(){if(bins)cudaFree(bins);}
#else
    void init(int){}
    void begin(){}
    void mark(Context&,const char*,int=-1){}
    void end(Context&){}
    void dump(int){}
#endif
};
