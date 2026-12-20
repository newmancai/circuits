#pragma once
#include "kernels.cuh"
struct Engine {
    Context g{};Plan *h;
    cudaStream_t stream;
    cudaGraphExec_t exec=nullptr;
    vector<void*> blobs;
    size_t bytes=0;
    int segments=0;
    bool direct=false;
    vector<int> levelPtr;
    template<class T>T *alloc(size_t n,const T *in=nullptr){
        T *p; OK(cudaMalloc(&p,max(n,size_t(1))*sizeof(T)));blobs.push_back(p);bytes+=n*sizeof(T);
        if(in&&n)OK(cudaMemcpy(p,in,n*sizeof(T),cudaMemcpyHostToDevice));return p;
    }
    template<class T>T *put(const vector<T>&v){return alloc(v.size(),v.data());}
    void init(Plan &p,int m,bool graph,bool use7){
        direct=use7&&!getenv("OLD_PANEL");
        h=&p;cudaDeviceProp prop;OK(cudaGetDeviceProperties(&prop,0));require(strstr(prop.name,"H200"),"H200 only");
        g.n=p.n;g.nnz=p.nz;g.rp=put(p.rp);g.col=put(p.col);g.source=put(p.source);
        g.p=put(p.p);g.q=put(p.q);g.diag=put(p.diag);g.li=put(p.li);g.ui=put(p.ui);
        g.rows=put(p.rows);g.dst=p.deviceMap?alloc<int>(p.ntarget):put(p.dst);g.order=put(p.order);
        g.nodes=put(p.nodes);g.panels=put(p.panels);g.tiles=put(p.tiles);
        g.fail=alloc<int>(1);g.mat=alloc<double>(p.nz+p.n);g.left=alloc<double>(p.li.size());
        g.out=alloc<double>(p.ui.size());g.a=alloc<double>(m);g.b=alloc<double>(p.n);g.x=alloc<double>(p.n);
        if(use7&&!getenv("OLD_NORM")){
            vector<Tile> seg;vector<int> row(p.nz);
            seg.reserve(p.n);
            for(int i=0;i<p.n;i++){
                fill(row.begin()+p.rp[i],row.begin()+p.rp[i+1],i);
                for(int j=p.rp[i];j<p.rp[i+1];j+=256)seg.push_back({i,j});
            }
            segments=seg.size();g.slotRow=put(row);g.normJobs=put(seg);g.norm=alloc<double>(p.n);
        }
        if(use7&&!getenv("OLD_BACK")){
            vector<Tile> tasks;tasks.reserve(p.n);
            for(auto b:p.batches){
                levelPtr.push_back(tasks.size());
                for(int a=b.begin;a<b.finish;a++){
                    int h=p.order[a];for(int z=0;z<p.nodes[h].s;z++)tasks.push_back({h,z});
                }
            }
            levelPtr.push_back(tasks.size());require(int(tasks.size())==p.n,"backward task count");g.backJobs=put(tasks);
            if(!getenv("INDIRECT")){
                vector<SolveTask> packed;packed.reserve(p.n);
                for(auto task:tasks){
                    Node z=p.nodes[task.node];
                    packed.push_back({z.out+task.block,z.ci,z.w,z.s==1?1:16,p.q[z.start+task.block]});
                }
                vector<int> cols=p.cols;
                for(auto &x:cols)if(x<p.n)x=p.q[x];
                g.packed=put(packed);g.cols=put(cols);
            }
        }
        if(!g.packed)g.cols=put(p.cols);
        if(p.deviceMap&&!p.placement.empty()){
            Tile *jobs=put(p.placement);int *columns=put(p.cols);
            OK(cudaDeviceSynchronize());
            buildMap<<<p.placement.size(),256>>>(g,jobs,columns);
            OK(cudaGetLastError());OK(cudaDeviceSynchronize());
        }
        OK(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
        OK(cudaDeviceSynchronize());
        if(graph){
            cudaGraph_t capture;
            OK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
            launch(nullptr);
            OK(cudaStreamEndCapture(stream,&capture));
            OK(cudaGraphInstantiate(&exec,capture,0ULL));OK(cudaGraphDestroy(capture));
        }
        printf("gpu name=%s graph=%d bytes=%zu\n",prop.name,int(graph),bytes);
    }
    void launch(cudaEvent_t *ev){
        OK(cudaMemsetAsync(g.fail,0,4,stream));
        if(ev)OK(cudaEventRecord(ev[0],stream));
        if(segments){
            OK(cudaMemsetAsync(g.norm,0,8*g.n,stream));
            segmentNorm<<<(segments+3)/4,128,0,stream>>>(g,segments);
            flatInput<<<(g.nnz+g.n+255)/256,256,0,stream>>>(g);
        }else loadInput<<<(g.n+3)/4,128,0,stream>>>(g);
        if(ev)OK(cudaEventRecord(ev[1],stream));
        for(auto &b:h->batches){
            if(direct)panel<true><<<(b.end-b.panels+3)/4,128,0,stream>>>(g,b.panels,b.end);
            else panel<false><<<(b.end-b.panels+3)/4,128,0,stream>>>(g,b.panels,b.end);
            if(b.last>b.tiles)updates<<<(b.last-b.tiles+3)/4,128,0,stream>>>(g,b.tiles,b.last);
        }
        if(ev)OK(cudaEventRecord(ev[2],stream));
        for(int l=int(h->batches.size())-1;l>=0;l--){
            auto b=h->batches[l];
            if(g.packed)packedBack<<<(levelPtr[l+1]-levelPtr[l]+3)/4,128,0,stream>>>(g,levelPtr[l],levelPtr[l+1]);
            else if(!levelPtr.empty())backRows<<<(levelPtr[l+1]-levelPtr[l]+3)/4,128,0,stream>>>(g,levelPtr[l],levelPtr[l+1]);
            else back<<<(b.finish-b.begin+3)/4,128,0,stream>>>(g,b.begin,b.finish);
        }
        if(ev)OK(cudaEventRecord(ev[3],stream));
        OK(cudaGetLastError());
    }
    void read(double *x){OK(cudaMemcpy(x,g.x,g.n*8,cudaMemcpyDeviceToHost));}
    void solve(const double *a,int m,const double *b,double *x,bool io,cudaEvent_t *ev=nullptr){
        if(io){
            OK(cudaMemcpyAsync(g.a,a,m*8,cudaMemcpyHostToDevice,stream));
            OK(cudaMemcpyAsync(g.b,b,g.n*8,cudaMemcpyHostToDevice,stream));
        }
        if(exec&&!ev)OK(cudaGraphLaunch(exec,stream));else launch(ev);
        if(io)OK(cudaMemcpyAsync(x,g.x,g.n*8,cudaMemcpyDeviceToHost,stream));
        int status=0;OK(cudaMemcpyAsync(&status,g.fail,4,cudaMemcpyDeviceToHost,stream));
        OK(cudaStreamSynchronize(stream));
        if(status){fprintf(stderr,"FAIL pivot/status=%d\n",status);exit(4);}
    }
    void probe(const double *a,int m,const double *b,double *x){
        cudaEvent_t ev[4];for(auto &e:ev)OK(cudaEventCreate(&e));
        solve(a,m,b,x,true,ev);
        float times[3];
        for(int i=0;i<3;i++)OK(cudaEventElapsedTime(times+i,ev[i],ev[i+1]));
        printf("probe scale=%.6f factor_forward=%.6f back=%.6f\n",times[0],times[1],times[2]);
        for(auto e:ev)OK(cudaEventDestroy(e));
    }
    ~Engine(){
        if(exec)cudaGraphExecDestroy(exec);cudaStreamDestroy(stream);
        for(auto p:blobs)cudaFree(p);
    }
};
