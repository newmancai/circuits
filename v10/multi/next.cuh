#pragma once
__global__ void collectRhs(Context a,Context b,const int *order,int count){
    int i=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(i>=count)return;
    auto z=b.nodes[order[i]];
    int k=threadIdx.x&31;
    if(k<z.s)b.mat[b.nnz+z.start+k]=a.mat[a.nnz+z.start+k];
}
__global__ void packDelta(double *dst,const double *a,const int *key,int n){
    int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)dst[i]=a[key[i]];
}
__global__ void addDelta(double *dst,const double *a,const int *key,int n){
    int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)dst[key[i]]+=a[i];
}
struct BranchEngine : Engine {
    int ng=1,fallback=0,comm=2,sp=1;
    Parts f;
    Slice slices[8];
    cudaGraphExec_t refineGraph=nullptr;
    cudaEvent_t beginFork=nullptr,reverseFork=nullptr,inputsReady=nullptr;
    void init(Plan &p,int m,bool graph,int version,const int*ap,const int*ai,const vector<double>&scale,bool rescue){
        ng=tune("PEERS",1);int num;OK(cudaGetDeviceCount(&num));
        require(graph&&ng>=1&&ng<=min(num,8)&&!rescue,"branch mode");
        if(ng==1){Engine::init(p,m,true,version,ap,ai,scale,false);return;}
        comm=tune("DELTA",2);sp=tune("SPARSE_INPUT",1);
        require((sp==1||sp==0)&&(comm==1||comm==2),"transfer modes");
        auto start=now();
        vector<future<void>> other;
        for(int i=1;i<ng;i++){
            OK(cudaSetDevice(0));OK(cudaDeviceEnablePeerAccess(i,0));
            other.push_back(async(launch::async,[&,i](){
                OK(cudaSetDevice(i));OK(cudaDeviceEnablePeerAccess(0,0));
                auto ep=new Engine;ep->init(p,m,false,version,ap,ai,scale,false);
                slices[i].e=ep;
            }));
        }
        Engine::init(p,m,false,version,ap,ai,scale,false);
        require(guard&&g.packed&&solo&&soloBack&&!suffix,"branch assumptions");
        double root=now();
        f.build(p,ng,int(p.batches.size())-bandDepth);
        double divided=now();
        for(auto&t:other)t.get();
        double ready=now();
        OK(cudaEventCreateWithFlags(&beginFork,cudaEventDisableTiming));
        OK(cudaEventCreateWithFlags(&reverseFork,cudaEventDisableTiming));
        OK(cudaEventCreateWithFlags(&inputsReady,cudaEventDisableTiming));
        other.clear();
        for(int i=1;i<ng;i++)other.push_back(async(launch::async,[&,i](){
            OK(cudaSetDevice(i));slices[i].build(slices[i].e,i,f);OK(cudaDeviceSynchronize());
        }));
        slices[0].build(this,0,f);
        for(auto&t:other)t.get();
        double built=now();
        int panels=0,tiles=0,pivots=0;
        for(int i=0;i<ng;i++){
            auto &q=slices[i];panels+=q.selected.back().end;tiles+=q.selected.back().last;pivots+=q.ptr.back();
            if(i){
                q.localKey=put(q.rootKeys);q.localRhs=put(q.rootRhs);
                if(comm==2)q.packedDelta=alloc<double>(q.nkeys);
                printf("traffic id=%d inputs=%d keys=%d rhs=%d\n",i,q.ninput,q.nkeys,q.nrhs);
            }
        }
        require(panels==p.batches[f.cut-1].end&&tiles==p.batches[f.cut-1].last&&pivots==levelPtr[f.cut],"partition counts");
        OK(cudaDeviceSynchronize());
        exec=capture(false);
        printf("construction init=%.6f split=%.6f join=%.6f schedule=%.6f graph=%.6f comm=%d sp=%d\n",root-start,divided-root,ready-divided,built-ready,now()-built,comm,sp);
    }
    cudaGraphExec_t capture(bool refine){
        cudaGraph_t cap;cudaGraphExec_t graph;
        OK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
        branches(nullptr,refine);
        OK(cudaStreamEndCapture(stream,&cap));OK(cudaGraphInstantiate(&graph,cap,0ULL));OK(cudaGraphDestroy(cap));
        return graph;
    }
    void improve(Slice& v,int lo,int hi,bool start){
        Engine *e=v.e;
        if(start&&v.ninv)diagCache<<<(v.ninv+3)/4,128,0,e->stream>>>(v.c,v.cache,v.ninv,e->inv);
        Quality q=e->quality;q.jobs=v.fix;
        for(int i=lo;i<hi;i++){
            int n=v.offsets[i+1]-v.offsets[i];if(!n)continue;
            if(v.ninv)correctionBatch<<<(n+3)/4,128,0,e->stream>>>(v.c,q,v.offsets[i],v.offsets[i+1],e->inv);
            else solveResidual<<<(n+3)/4,128,0,e->stream>>>(v.c,q,v.offsets[i],v.offsets[i+1]);
        }
    }
    void branches(cudaEvent_t *ev,bool refine){
        OK(cudaEventRecord(beginFork,stream));
        if(ev)OK(cudaEventRecord(ev[0],stream));
        if(refine){
            OK(cudaMemsetAsync(g.fail,0,8,stream));
            resetResidual<<<(g.n+255)/256,256,0,stream>>>(g,quality);
        }else inputPart();
        if(refine||sp)OK(cudaEventRecord(inputsReady,stream));
        for(int i=0;i<ng;i++){
            auto &v=slices[i];auto e=v.e;auto s=e->stream;
            if(i){
                OK(cudaSetDevice(i));OK(cudaStreamWaitEvent(s,beginFork));
                if(refine){
                    OK(cudaMemsetAsync(v.c.fail,0,8,s));
                    if(v.nrhs)clearSchur<<<(v.nrhs+255)/256,256,0,s>>>(v.c.mat,v.rhs,v.nrhs);
                    OK(cudaStreamWaitEvent(s,inputsReady));
                    int count=v.optr.back();
                    if(count)collectRhs<<<(count+3)/4,128,0,s>>>(g,v.c,v.c.order,count);
                }else if(sp){
                    OK(cudaMemsetAsync(v.c.fail,0,8,s));
                    OK(cudaMemsetAsync(v.c.mat,0,8ULL*(v.c.nnz+v.c.n),s));
                    OK(cudaStreamWaitEvent(s,inputsReady));
                    if(v.ninput)sendSolution<<<(v.ninput+255)/256,256,0,s>>>(v.c.mat,g.mat,v.input,v.ninput);
                }else{
                    pullPair<<<(max(inputSize,g.n)+255)/256,256,0,s>>>(v.c,g,inputSize);
                    e->inputPart();
                    if(v.nkeys)clearSchur<<<(v.nkeys+255)/256,256,0,s>>>(v.c.mat,v.key,v.nkeys);
                }
            }
            if(refine)improve(v,0,f.cut,true);else e->forwardPart(v.c,v.flat,v.selected,0,f.cut);
            if(i){
                int k=refine?v.nrhs:v.nkeys;
                if(comm==2&&k)packDelta<<<(k+255)/256,256,0,s>>>(v.packedDelta,v.c.mat,refine?v.rhs:v.key,k);
                OK(cudaEventRecord(v.end,s));
            }
        }
        OK(cudaSetDevice(0));
        for(int i=1;i<ng;i++){
            auto &v=slices[i];OK(cudaStreamWaitEvent(stream,v.end));
            int n=refine?v.nrhs:v.nkeys;auto key=refine?v.localRhs:v.localKey;
            if(!n)continue;
            if(comm==2)addDelta<<<(n+255)/256,256,0,stream>>>(g.mat,v.packedDelta,key,n);
            else sumSchur<<<(n+255)/256,256,0,stream>>>(g.mat,v.c.mat,key,n);
        }
        if(ev)OK(cudaEventRecord(ev[1],stream));
        if(refine)improve(slices[0],f.cut,h->batches.size(),false);
        else forwardPart(g,panelJobs,h->batches,f.cut,h->batches.size());
        Context target=g;if(refine)target.x=quality.delta;
        backward(target,f.cut);
        if(ev)OK(cudaEventRecord(ev[2],stream));
        OK(cudaEventRecord(reverseFork,stream));
        slices[0].down(target.x);
        for(int i=1;i<ng;i++){
            auto &v=slices[i];auto s=v.e->stream;
            OK(cudaSetDevice(i));OK(cudaStreamWaitEvent(s,reverseFork));
            if(v.nwant)sendSolution<<<(v.nwant+255)/256,256,0,s>>>(v.c.x,target.x,v.want,v.nwant);
            v.down(v.c.x);
            if(v.nsol)sendSolution<<<(v.nsol+255)/256,256,0,s>>>(target.x,v.c.x,v.placed,v.nsol);
            OK(cudaEventRecord(v.end,s));
        }
        OK(cudaSetDevice(0));
        for(int i=1;i<ng;i++){
            auto &v=slices[i];OK(cudaStreamWaitEvent(stream,v.end));
            receiveError<<<1,1,0,stream>>>(g.fail,v.c.fail);
        }
        if(ev)OK(cudaEventRecord(ev[3],stream));
        if(dc)restoreColumns<<<(g.n+255)/256,256,0,stream>>>(target.x,dc,g.n);
        if(refine)finishCorrection<<<(g.n+255)/256,256,0,stream>>>(g,quality);
        residual();OK(cudaGetLastError());
        if(ev)OK(cudaEventRecord(ev[4],stream));
    }
    void solve(const double*a,int m,const double*b,double*x,bool io,cudaEvent_t *ev=nullptr){
        if(ng==1){Engine::solve(a,m,b,x,io,ev);return;}
        if(io){
            OK(cudaMemcpyAsync(g.a,a,8ULL*m,cudaMemcpyHostToDevice,stream));
            OK(cudaMemcpyAsync(g.b,b,8ULL*g.n,cudaMemcpyHostToDevice,stream));
        }
        calls++;
        for(int k=0;;k++){
            if(!k){
                if(ev)branches(ev,false);else OK(cudaGraphLaunch(exec,stream));
            }else{
                if(!refineGraph)refineGraph=capture(true);
                OK(cudaGraphLaunch(refineGraph,stream));corrections++;
            }
            if(io)OK(cudaMemcpyAsync(x,g.x,8ULL*g.n,cudaMemcpyDeviceToHost,stream));
            int st[2];OK(cudaMemcpyAsync(st,g.fail,8,cudaMemcpyDeviceToHost,stream));OK(cudaStreamSynchronize(stream));
            if(!st[0]&&!st[1]&&(k||!forceIr))break;
            if(st[0]||k>=irLimit){
                auto saved=exec;exec=nullptr;fallback++;
                Engine::solve(a,m,b,x,false);exec=saved;if(io)read(x);
                break;
            }
        }
    }
    void probe(const double*a,int m,const double*b,double*x){
        if(ng==1){Engine::probe(a,m,b,x);return;}
        cudaEvent_t ev[5];for(auto &t:ev)OK(cudaEventCreate(&t));
        solve(a,m,b,x,true,ev);
        float t[4];for(int j=0;j<4;j++)OK(cudaEventElapsedTime(t+j,ev[j],ev[j+1]));
        printf("branch_probe prefix_merge=%.6f suffix=%.6f down=%.6f residual=%.6f fallback=%d\n",t[0],t[1],t[2],t[3],fallback);
        printf("quality guard=1 calls=%d corrections=%d above_target=%d tolerance=%.4g\n",calls,corrections,unsatisfied,quality.tolerance);
        for(auto &z:ev)OK(cudaEventDestroy(z));
    }
    ~BranchEngine(){
        if(ng==1)return;
        if(exec){cudaGraphExecDestroy(exec);exec=nullptr;}
        if(refineGraph)cudaGraphExecDestroy(refineGraph);
        cudaEventDestroy(beginFork);cudaEventDestroy(reverseFork);cudaEventDestroy(inputsReady);
        for(int i=1;i<ng;i++){cudaSetDevice(i);cudaEventDestroy(slices[i].end);delete slices[i].e;}
        cudaSetDevice(0);
    }
};
