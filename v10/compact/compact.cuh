#pragma once
// Numerical operations for thin, shallow elimination DAGs. Each pivot has
// one writer for its diagonal, RHS, and the two off-diagonal arms. This
// left-looking phase only reads the finished entries of predecessor pivots.
struct ThinOp {int dst,from,len,divide;};
struct ThinStep {int first,last,upper,rhs;};
struct ThinGpu {
    const ThinOp *ops;const ThinStep *pivot;
    const int2 *terms,*edges;
    const int *order,*ptr;
    int start,levels;
};
__device__ __forceinline__ void thinFactor(const ThinGpu &p,double *x,int *bad,int k){
    int lane=threadIdx.x&31;
    ThinStep st=p.pivot[k];
    double d=1.;
    for(int b=st.first;b<st.last;b+=32){
        bool active=b+lane<st.last;
        ThinOp op=active?p.ops[b+lane]:ThinOp{0,0,0,0};
        double w=active?x[op.dst]:0.;
        for(int z=0;z<op.len;z++){
            int2 t=p.terms[op.from+z];
            w=fma(-x[t.x],x[t.y],w);
        }
        if(b==st.first){
            d=__shfl_sync(0xffffffffu,w,0);
            if(!isfinite(d)||fabs(d)<=1.e-30){
                if(!lane)atomicCAS(bad,0,k+1);
                d=1.;
            }
        }
        if(active)x[op.dst]=op.divide?w/d:w;
    }
}
__device__ __forceinline__ void thinBack(const ThinGpu &p,const Context&g,int k){
    ThinStep st=p.pivot[k];
    int lane=threadIdx.x&31;
    double total=0.;
    for(int u=lane;u<st.last-st.upper;u+=32){
        int2 r=p.edges[st.upper+u];
        total=fma(g.mat[r.x],g.x[r.y],total);
    }
    for(int bit=16;bit;bit>>=1)total+=__shfl_down_sync(0xffffffffu,total,bit);
    if(!lane)g.x[g.q[k]]=g.mat[st.rhs]-total;
}
template<bool back> __global__ void thinLevel(ThinGpu p,Context g,int first,int last){
    int j=first+(threadIdx.x+blockIdx.x*blockDim.x)/32;
    if(j>=last)return;
    int k=p.order[j];
    if constexpr(back)thinBack(p,g,k);
    else thinFactor(p,g.mat,g.fail,k);
}
__global__ void thinTail(ThinGpu p,Context g){
    unsigned lane=threadIdx.x>>5,step=blockDim.x>>5;
    for(int i=p.start;i<p.levels;++i){
        int end=p.ptr[i+1];
        for(int j=p.ptr[i]+lane;j<end;j+=step)
            thinFactor(p,g.mat,g.fail,p.order[j]);
        __syncthreads();
    }
    for(int i=p.levels-1;i>=p.start;--i){
        int end=p.ptr[i+1];
        for(int j=p.ptr[i]+lane;j<end;j+=step)thinBack(p,g,p.order[j]);
        __syncthreads();
    }
}
struct ThinSchedule{
    bool enabled=false;
    ThinGpu p{};
    vector<int> ptr;
    int warps=16;
    template<class E> void setup(E& e,const Plan&a){
        int mode=tune("THIN",1);
        if(!mode||!e.guard||e.dc||!e.segments||e.forceIr||tune("PEERS",1)>1||
           a.n>16384||a.nz>240000||a.work>1500000||a.denseBase<a.n)return;
        int n=a.n;
        vector<int> dep(n),diag(n,-1),pos(n,-1);
        vector<vector<int>> lo(n),up(n);
        vector<vector<int2>> mul(a.nz+n);
        for(int i=0;i<n;i++){
            if(a.rp[i+1]-a.rp[i]>96)return;
            for(int j=a.rp[i];j<a.rp[i+1];j++){
                int u=a.col[j];
                if(u==i)diag[i]=j;
                else if(u<i)lo[u].push_back(j);
                else up[i].push_back(j);
            }
            if(diag[i]<0)return;
        }
        size_t count=0;
        for(int i=0;i<n;i++){
            if(lo[i].size()+up[i].size()>94)return;
            for(int j=a.rp[i];j<a.rp[i+1];j++)pos[a.col[j]]=j;
            for(int j=a.rp[i];j<a.rp[i+1];j++){
                int k=a.col[j];
                if(k==i)continue;
                if(k>i){dep[k]=max(dep[k],1+dep[i]);continue;}
                dep[i]=max(dep[i],1+dep[k]);
                mul[a.nz+i].push_back(make_int2(j,a.nz+k));
                for(int q:up[k]){
                    int z=pos[a.col[q]];
                    if(z<a.rp[i]||z>=a.rp[i+1])return;
                    if(++count>1800000)return;
                    mul[z].push_back(make_int2(j,q));
                }
            }
            // Propagate after all lower neighbours, including edges which
            // were not accompanied by their transposes.
            for(int j:up[i])dep[a.col[j]]=max(dep[a.col[j]],dep[i]+1);
        }
        int levels=1+*max_element(dep.begin(),dep.end());
        if(levels>96)return;
        vector<ThinOp> ops;vector<ThinStep> pivot;
        vector<int2> terms,edges;
        vector<int> order;
        for(int i=0;i<n;i++){
            int begin=ops.size();
            auto insert=[&](int s,int norm,int dst=-1){
                ops.push_back({s,int(terms.size()),int(mul[s].size()),norm});
                terms.insert(terms.end(),mul[s].begin(),mul[s].end());
                edges.push_back(make_int2(s,dst));
            };
            insert(diag[i],0);insert(a.nz+i,1);
            for(int j:lo[i])insert(j,0);
            int upper=ops.size();
            for(int j:up[i])insert(j,1,a.q[a.col[j]]);
            pivot.push_back({begin,int(ops.size()),upper,a.nz+i});
        }
        for(int k=0;k<levels;k++){
            ptr.push_back(order.size());
            for(int i=0;i<n;i++)if(dep[i]==k)order.push_back(i);
        }
        ptr.push_back(n);
        if(ops.size()!=size_t(n+a.nz))return;
        warps=tune("THIN_WARPS",16);
        require(warps>=1&&warps<=32,"thin warps");
        int tail=levels,limit=tune("THIN_LIMIT",32);
        while(tail>0&&ptr[tail]-ptr[tail-1]<=limit)tail--;
        p={e.put(ops),e.put(pivot),e.put(terms),e.put(edges),e.put(order),e.put(ptr),tail,levels};
        enabled=true;
        printf("thin levels=%d split=%d tailwarps=%d products=%zu width=",levels,tail,warps,terms.size());
        for(int i=0;i<levels;i++)printf("%d,",ptr[i+1]-ptr[i]);
        printf("\n");
    }
    void run(Context g,cudaStream_t s,cudaEvent_t *ev){
        for(int i=0;i<p.start;++i)
            thinLevel<false><<<(ptr[i+1]-ptr[i]+3)/4,128,0,s>>>(p,g,ptr[i],ptr[i+1]);
        if(p.start<p.levels)thinTail<<<1,32*warps,0,s>>>(p,g);
        // If the tail was fused, ev[2] is not the original forward/back boundary.
        if(ev)OK(cudaEventRecord(ev[2],s));
        for(int i=p.start-1;i>=0;--i)
            thinLevel<true><<<(ptr[i+1]-ptr[i]+3)/4,128,0,s>>>(p,g,ptr[i],ptr[i+1]);
    }
};
