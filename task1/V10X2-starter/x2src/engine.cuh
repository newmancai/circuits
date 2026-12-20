#pragma once
#include "kernels.cuh"
#include "single.cuh"
#include "chain.cuh"
#include "band.cuh"
#include "panel_v10.cuh"
#include "tiles.cuh"
#include "refine.cuh"
#include "fix.cuh"
#include "resources.cuh"
struct Replan {int pivot;};
__global__ void columnScale(const double *a,const double *d,const int *ci,double *scaled,int m){
    int k=blockIdx.x*blockDim.x+threadIdx.x;
    if(k<m)scaled[k]=a[k]*d[ci[k]];
}
__global__ void restoreColumns(double *x,const double *d,int n){
    int k=blockIdx.x*blockDim.x+threadIdx.x;
    if(k<n)x[k]*=d[k];
}
struct Engine {
    Context g{};Plan *h;
    SampledLaunches samples;
    cudaStream_t stream;
    cudaGraphExec_t exec=nullptr;
    vector<void*> blobs;
    size_t bytes=0;
    int segments=0,owner=0;
    bool direct=false,solo=false,soloBack=false,atomicOnly=false;
    int groupMode=0,panelWarps=4;
    vector<int> groupFlags,refillType;
    Refill *panelJobs=nullptr;
    int *indices=nullptr;
    int gatherMode=0,eager=0;
    Quality quality{};
    bool guard=false,forceIr=false,canReplan=false;
    double *dc=nullptr,*scaledValues=nullptr;
    int inputSize=0;
    int wideCount=0,chunkCount=0,irLimit=2,corrections=0,unsatisfied=0,calls=0;
    vector<int> corrPtr;
    cudaGraphExec_t rescueExec=nullptr;
    vector<int> levelPtr;
    int suffix=0,clusterMode=0,pairMode=0;
    Node *reverseOrder=nullptr;
    vector<Segment> parts;
    SegmentContext sc{};
    double *boundary=nullptr;
    int bandDepth=0,special=0;
    int *cacheJobs=nullptr,cacheCount=0;
    Tile *singletons=nullptr;int singles=0;
    double *inv=nullptr;bool defer=false;
    template<class T>T *alloc(size_t n,const T *in=nullptr){
        T *p; OK(cudaMalloc(&p,max(n,size_t(1))*sizeof(T)));blobs.push_back(p);bytes+=n*sizeof(T);
        if(in&&n)OK(cudaMemcpy(p,in,n*sizeof(T),cudaMemcpyHostToDevice));return p;
    }
    template<class T>T *put(const vector<T>&v){return alloc(v.size(),v.data());}
    void init(Plan &p,int m,bool graph,int version,const int *ap,const int *ai,const vector<double>&scale,bool rescue){
        bool use7=version>=7;
        solo=version>=10&&!getenv("OLD_UPDATE");
        soloBack=version>=10&&!getenv("OLD_SINGLE_BACK");
        atomicOnly=version>=10&&tune("ATOMIC_ONLY",1);
        guard=version>=10&&!getenv("NO_CHECK")&&!getenv("OLD_NORM");
        forceIr=tune("FORCE_IR",rescue||(version>=10&&p.work>20000000000LL));
        canReplan=!rescue&&version==10&&tune("RETRY",1);
        inputSize=m;
        if(!scale.empty()){
            require(guard&&scale.size()==size_t(p.n),"column scaling needs original matrix");
            dc=put(scale);scaledValues=alloc<double>(m);
        }
        irLimit=tune("IR_LIMIT",2);
        direct=use7&&!getenv("OLD_PANEL");
        owner=version>=10&&direct?tune("OWNER",2):0;
        groupMode=version>=10?tune("GROUP",p.work>20000000000LL?4:7):0;
        panelWarps=version>=10?tune("PANEL_WARPS",4):4;
        require(panelWarps==1||panelWarps==2||panelWarps==4,"PANEL_WARPS");
        if(groupMode)for(auto &b:p.batches){
            bool all16=true,blocks=true;int widest=0;
            for(int i=b.begin;i<b.finish;i++){
                Node z=p.nodes[p.order[i]];
                all16&=z.s==16;blocks&=z.s>1;widest=max(widest,z.w);
            }
            groupFlags.push_back((all16?1:0)|2|(blocks&&widest>=96?4:0));
        }
        h=&p;cudaDeviceProp prop;OK(cudaGetDeviceProperties(&prop,0));require(strstr(prop.name,"H200"),"H200 only");
        g.n=p.n;g.nnz=p.nz;g.rp=put(p.rp);g.col=put(p.col);g.source=put(p.source);
        g.p=put(p.p);g.q=put(p.q);g.diag=put(p.diag);g.li=put(p.li);g.ui=put(p.ui);
        g.rows=put(p.rows);g.dst=p.deviceMap?alloc<int>(p.ntarget):put(p.dst);g.order=put(p.order);
        g.nodes=put(p.nodes);g.panels=put(p.panels);g.tiles=put(p.tiles);
        g.fail=alloc<int>(2);g.mat=alloc<double>(size_t(p.nz)+p.n+2);g.left=alloc<double>(p.li.size());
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
        pairMode=!rescue?tune("PAIR_PANEL",0):0;
        clusterMode=tune("CHAIN",0);
        require((clusterMode==0||clusterMode==4||clusterMode==8)&&pairMode>=0&&pairMode<=2,"experimental modes");
        if(g.packed&&clusterMode&&soloBack){
            vector<Node> last;
            for(int l=int(p.batches.size())-1;l>=0;l--){
                auto b=p.batches[l];
                if(b.finish-b.begin!=1)break;
                Node z=p.nodes[p.order[b.begin]];
                if(z.s<=1)break;
                last.push_back(z);
            }
            if(last.size()>=4){reverseOrder=put(last);suffix=int(last.size());}
        }
        printf("extension pair=%d cluster=%d suffix=%d\n",pairMode,clusterMode,suffix);
        int bands=tune("BANDS",p.batches.size()>=64?3:0);special=tune("SPECIAL",1);
        if(g.packed&&soloBack&&!clusterMode&&bands&&p.batches.size()>=8){
            SegmentPlan m;
            m.build(p,tune("CAP",64),tune("HEIGHT",10),bands,tune("SKEW",6));
            if(!m.bins.empty()){
                parts=m.bins;
                bandDepth=int(p.batches.size())-parts.back().bottom;
                sc.columns=put(m.columns);sc.rows=put(m.rows);
                sc.order=put(m.order);sc.cells=put(m.cells);
                if(!m.rows.empty())boundary=alloc<double>(p.n);
            }
        }
        defer=tune("DEFER_PIVOTS",1);
        if(guard){
            if(tune("EXACT_ZEROS",1)){
                vector<Tile> v;vector<int> hit(p.n);
                for(int i=0;i<p.n;i++)if(ap[i+1]==ap[i]+1){
                    int col=ai[ap[i]];
                    require(hit[col]++==0,"singular singleton rows");
                    v.push_back({i,ap[i]});
                }
                singles=v.size();if(singles)singletons=put(v);
            }
            if(tune("CACHE_DIAG",1)&&p.numblocks>0){
                vector<int> ids;
                for(int k=0;k<int(p.nodes.size());k++)if(p.nodes[k].s>1)ids.push_back(k);
                cacheJobs=put(ids);cacheCount=ids.size();
                inv=alloc<double>(p.diag.size());
            }
            quality.tolerance=getenv("CWISE")?atof(getenv("CWISE")):1.e-10;
            vector<int> wide;
            for(int i=0;i<p.n;i++)if(ap[i+1]-ap[i]>256)wide.push_back(i);
            wideCount=wide.size();quality.wide=put(wide);
            quality.width=tune("RES_CHUNK",2048);
            require(quality.width==0||(quality.width>=256&&quality.width<=1048576),"RES_CHUNK");
            if(quality.width){
                vector<int> ptr(1);vector<Tile> jobs;
                for(int i:wide){
                    for(int j=ap[i];j<ap[i+1];j+=quality.width)jobs.push_back({i,j});
                    ptr.push_back(jobs.size());
                }
                if(jobs.size()>wide.size()){
                    chunkCount=jobs.size();
                    quality.begin=put(ptr);quality.chunks=put(jobs);
                    quality.partial=alloc<Partial>(chunkCount);
                }
            }
            quality.rp=alloc<int>(p.n+1,ap);quality.ci=alloc<int>(m,ai);
            quality.res=alloc<double>(p.n);quality.delta=alloc<double>(p.n);
            vector<Tile> jobs;jobs.reserve(p.nodes.size());
            for(const auto& b:p.batches){
                corrPtr.push_back(jobs.size());
                for(int i=b.begin;i<b.finish;i++){
                    int h=p.order[i];auto z=p.nodes[h];
                    for(int j=0;j<max(1,z.m);j+=256)jobs.push_back({h,j});
                }
            }
            corrPtr.push_back(jobs.size());quality.jobs=put(jobs);
        }
        if(p.denseBase<p.n||p.deviceMap)g.mapCols=g.packed?put(p.cols):g.cols;
        if(p.deviceMap&&!p.placement.empty()){
            Tile *jobs=put(p.placement);int *columns=g.mapCols;
            OK(cudaDeviceSynchronize());
            buildMap<<<p.placement.size(),256>>>(g,jobs,columns);
            OK(cudaGetLastError());OK(cudaDeviceSynchronize());
        }
        gatherMode=tune("GATHER",p.batches.size()>=64&&p.work<20000000000LL?3:0);eager=tune("APPROX",0);
        if(gatherMode&&direct){
            vector<Refill> flat(p.panels.size());
            long long count=0;
            for(auto& b:p.batches){
                bool all=true,any=false;
                for(int i=b.begin;i<b.finish;i++){
                    auto z=p.nodes[p.order[i]];all&=z.s>1;any|=z.s>1;
                }
                int meth=!any?0:all?(b.finish==b.begin+1&&p.nodes[p.order[b.begin]].s==16?4:2):1;
                if(!(meth&gatherMode))meth=0;
                refillType.push_back(meth);
                for(int i=b.panels;i<b.end;i++){
                    auto task=p.panels[i];auto z=p.nodes[task.node];
                    int base=-1;
                    if(meth&&z.s>1&&task.block<z.w){base=int(count);count+=512;}
                    flat[i]={z.start,z.s,z.m,z.w,task.block,z.left,z.out,base};
                }
            }
            if(count>0&&count<=128000000LL){
                double dummy[2]={0.,1.};
                OK(cudaMemcpy(g.mat+g.nnz+g.n,dummy,16,cudaMemcpyHostToDevice));
                panelJobs=put(flat);indices=alloc<int>(count);
                compileTiles<<<(unsigned)flat.size(),128>>>(g,indices,panelJobs,int(flat.size()));
                OK(cudaGetLastError());OK(cudaDeviceSynchronize());
            }
            printf("warp_tables mode=%d jobs=%zu entries=%lld enabled=%d\n",gatherMode,flat.size(),count,int(indices!=nullptr));
        }
        OK(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
        samples.init(p.depth);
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
        samples.begin();
        OK(cudaMemsetAsync(g.fail,0,8,stream));
        if(ev)OK(cudaEventRecord(ev[0],stream));
        if(segments){
            Context work=g;
            if(dc){
                columnScale<<<(inputSize+255)/256,256,0,stream>>>(g.a,dc,quality.ci,scaledValues,inputSize);
                work.a=scaledValues;
            }
            OK(cudaMemsetAsync(g.norm,0,8*g.n,stream));
            samples.mark(g,"norm");
            segmentNorm<<<(segments+3)/4,128,0,stream>>>(work,segments);
            samples.mark(g,"input");
            flatInput<<<(g.nnz+g.n+255)/256,256,0,stream>>>(work);
        }else {samples.mark(g,"input");loadInput<<<(g.n+3)/4,128,0,stream>>>(g);}
        if(ev)OK(cudaEventRecord(ev[1],stream));
        int k=0;
        for(auto &b:h->batches){
            Node z=h->nodes[h->order[b.begin]];
            int flags=groupMode?(groupFlags[k]&groupMode):0;
            k++;
            samples.mark(g,"panel",z.level);
            int size=(b.end-b.panels+panelWarps-1)/panelWarps;
            if(indices&&refillType[k-1]){
                if(refillType[k-1]==1){
                    if(eager)gatherPanel<true,true><<<size,32*panelWarps,0,stream>>>(g,panelJobs,indices,b.panels,b.end);
                    else gatherPanel<true,false><<<size,32*panelWarps,0,stream>>>(g,panelJobs,indices,b.panels,b.end);
                }else{
                    if(eager)gatherPanel<false,true><<<size,32*panelWarps,0,stream>>>(g,panelJobs,indices,b.panels,b.end);
                    else gatherPanel<false,false><<<size,32*panelWarps,0,stream>>>(g,panelJobs,indices,b.panels,b.end);
                }
            }else if(owner&&b.finish==b.begin+1&&z.s==16){
                if(pairMode)ownerPanel<4><<<size,32*panelWarps,0,stream>>>(g,z);
                else if(owner==3)ownerPanel<3><<<size,32*panelWarps,0,stream>>>(g,z);
                else if(owner==2)ownerPanel<2><<<size,32*panelWarps,0,stream>>>(g,z);
                else ownerPanel<1><<<size,32*panelWarps,0,stream>>>(g,z);
            }else if(owner==2&&(flags&1)){
                if(pairMode==2)pairedPanels<<<size,32*panelWarps,0,stream>>>(g,b.panels,b.end);
                else groupPanel<<<size,32*panelWarps,0,stream>>>(g,b.panels,b.end);
            }else if(direct&&defer)panel<true,true><<<(b.end-b.panels+3)/4,128,0,stream>>>(g,b.panels,b.end);
            else if(direct)panel<true><<<(b.end-b.panels+3)/4,128,0,stream>>>(g,b.panels,b.end);
            else panel<false><<<(b.end-b.panels+3)/4,128,0,stream>>>(g,b.panels,b.end);
            int count=b.last-b.tiles;
            if(count>0){
                samples.mark(g,"update",z.level);
                if(solo&&b.finish==b.begin+1&&z.s>1){
                    if(atomicOnly)singleUpdate<false><<<(count+3)/4,128,0,stream>>>(g,z,count);
                    else singleUpdate<true><<<(count+3)/4,128,0,stream>>>(g,z,count);
                }else if(solo&&(flags&2))groupUpdate<<<(count+3)/4,128,0,stream>>>(g,b.tiles,b.last);
                else updates<<<(count+3)/4,128,0,stream>>>(g,b.tiles,b.last);
            }
        }
        if(ev)OK(cudaEventRecord(ev[2],stream));
        backward(g);
        if(dc)restoreColumns<<<(g.n+255)/256,256,0,stream>>>(g.x,dc,g.n);
        if(ev)OK(cudaEventRecord(ev[3],stream));
        if(guard)residual();
        samples.end(g);
        if(ev)OK(cudaEventRecord(ev[4],stream));
        OK(cudaGetLastError());
    }
    void backward(Context g){
        if(suffix){
            if(clusterMode==8)pairCluster<<<8,256,0,stream>>>(g,reverseOrder,suffix);
            else tailCluster<<<4,256,0,stream>>>(g,reverseOrder,suffix);
        }
        for(auto s:parts){
            if(s.nj){
                samples.mark(g,"outside",s.top);
                fringeProduct<<<(s.nj+3)/4,128,0,stream>>>(g,sc,s,boundary);
            }
            samples.mark(g,"band",s.top);
            if(special)segmentBack<true><<<1,1024,0,stream>>>(g,sc,s,boundary);
            else segmentBack<false><<<1,1024,0,stream>>>(g,sc,s,boundary);
        }
        for(int l=int(h->batches.size())-1-suffix-bandDepth;l>=0;l--){
            auto b=h->batches[l];
            samples.mark(g,"back",l);
            Node z=h->nodes[h->order[b.begin]];
            if(soloBack&&g.packed&&b.finish==b.begin+1&&z.s>1)
                singleBack<256><<<(z.s+3)/4,256,0,stream>>>(g,z);
            else if(soloBack&&g.packed&&groupMode&&(groupFlags[l]&groupMode&4))
                groupBack<<<4*(b.finish-b.begin),256,0,stream>>>(g,b.begin);
            else if(g.packed)packedBack<<<(levelPtr[l+1]-levelPtr[l]+3)/4,128,0,stream>>>(g,levelPtr[l],levelPtr[l+1]);
            else if(!levelPtr.empty())backRows<<<(levelPtr[l+1]-levelPtr[l]+3)/4,128,0,stream>>>(g,levelPtr[l],levelPtr[l+1]);
            else back<<<(b.finish-b.begin+3)/4,128,0,stream>>>(g,b.begin,b.finish);
        }
    }
    void residual(){
        if(singles)restoreForcedZeros<<<(singles+255)/256,256,0,stream>>>(g,quality,singletons,singles);
        samples.mark(g,"residual");
        checkRows<8><<<(g.n+15)/16,128,0,stream>>>(g,quality);
        if(chunkCount){
            samples.mark(g,"wide");
            checkRows<512,true><<<chunkCount,512,0,stream>>>(g,quality);
            samples.mark(g,"merge");
            mergeResidual<<<(wideCount+3)/4,128,0,stream>>>(g,quality,wideCount);
        }else if(wideCount){
            samples.mark(g,"wide");
            checkRows<512><<<wideCount,512,0,stream>>>(g,quality);
        }
    }
    void correction(){
        OK(cudaMemsetAsync(g.fail,0,8,stream));
        if(cacheCount)diagCache<<<(cacheCount+3)/4,128,0,stream>>>(g,cacheJobs,cacheCount,inv);
        resetResidual<<<(g.n+255)/256,256,0,stream>>>(g,quality);
        for(int l=0;l<int(h->batches.size());l++){
            int count=corrPtr[l+1]-corrPtr[l];
            if(cacheCount)correctionBatch<<<(count+3)/4,128,0,stream>>>(g,quality,corrPtr[l],corrPtr[l+1],inv);
            else solveResidual<<<(count+3)/4,128,0,stream>>>(g,quality,corrPtr[l],corrPtr[l+1]);
        }
        Context delta=g;delta.x=quality.delta;
        backward(delta);
        if(dc)restoreColumns<<<(g.n+255)/256,256,0,stream>>>(quality.delta,dc,g.n);
        finishCorrection<<<(g.n+255)/256,256,0,stream>>>(g,quality);
        residual();OK(cudaGetLastError());
    }
    void read(double *x){OK(cudaMemcpy(x,g.x,g.n*8,cudaMemcpyDeviceToHost));}
    void solve(const double *a,int m,const double *b,double *x,bool io,cudaEvent_t *ev=nullptr){
        if(io){
            OK(cudaMemcpyAsync(g.a,a,m*8,cudaMemcpyHostToDevice,stream));
            OK(cudaMemcpyAsync(g.b,b,g.n*8,cudaMemcpyHostToDevice,stream));
        }
        if(exec&&!ev)OK(cudaGraphLaunch(exec,stream));else launch(ev);
        calls++;
        for(int k=0;;k++){
            if(io)OK(cudaMemcpyAsync(x,g.x,g.n*8,cudaMemcpyDeviceToHost,stream));
            int status[2]={};OK(cudaMemcpyAsync(status,g.fail,8,cudaMemcpyDeviceToHost,stream));
            OK(cudaStreamSynchronize(stream));
            if(status[0]){
                if(canReplan&&calls==1)throw Replan{status[0]};
                fprintf(stderr,"FAIL pivot/status=%d\n",status[0]);exit(4);
            }
            if(!guard||(!status[1]&&!(k==0&&forceIr)))break;
            if(k>=irLimit){unsatisfied++;break;}
            corrections++;
            // Capture the correction only on first use and charge its setup
            // to that solve. A correction reuses the original numeric factors.
            if(exec&&!rescueExec){
                cudaGraph_t capture;
                OK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
                correction();
                OK(cudaStreamEndCapture(stream,&capture));
                OK(cudaGraphInstantiate(&rescueExec,capture,0ULL));OK(cudaGraphDestroy(capture));
            }
            if(rescueExec)OK(cudaGraphLaunch(rescueExec,stream));else correction();
        }
    }
    void probe(const double *a,int m,const double *b,double *x){
        cudaEvent_t ev[5];for(auto &e:ev)OK(cudaEventCreate(&e));
        solve(a,m,b,x,true,ev);
        float times[4];
        for(int i=0;i<4;i++)OK(cudaEventElapsedTime(times+i,ev[i],ev[i+1]));
        printf("probe scale=%.6f factor_forward=%.6f back=%.6f check=%.6f\n",times[0],times[1],times[2],times[3]);
        printf("quality guard=%d calls=%d corrections=%d above_target=%d tolerance=%.4g\n",int(guard),calls,corrections,unsatisfied,quality.tolerance);
        for(auto e:ev)OK(cudaEventDestroy(e));
    }
    ~Engine(){
        if(rescueExec)cudaGraphExecDestroy(rescueExec);if(exec)cudaGraphExecDestroy(exec);cudaStreamDestroy(stream);
        for(auto p:blobs)cudaFree(p);
    }
};
