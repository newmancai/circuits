#pragma once
#include "partition.h"
// Independent branches never touch each other's factors. A worker starts
// its suffix-suffix block at zero, so only the Schur delta crosses NVLink.
__global__ void clearSchur(double *a,const int *key,int n){
    int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)a[key[i]]=0.;
}
__global__ void sumSchur(double *base,const double *delta,const int *key,int n){
    int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)base[key[i]]+=delta[key[i]];
}
__global__ void sendSolution(double *dst,const double *src,const int *key,int n){
    int i=blockIdx.x*blockDim.x+threadIdx.x;if(i<n)dst[key[i]]=src[key[i]];
}
__global__ void receiveError(int *dst,const int *src){
    if(!threadIdx.x&&src[0])dst[0]=src[0];
}
struct Slice {
    Context c{};
    vector<Batch> selected;
    vector<int> ptr,optr;
    Refill *flat=nullptr;
    int nkeys=0,nsol=0,nwant=0;
    int *key=nullptr,*placed=nullptr,*want=nullptr;
    cudaEvent_t end=nullptr;
    Engine *e=nullptr;
    void build(Engine *ep,int id,const Parts& f){
        e=ep;
        const Plan &p=*e->h;c=e->g;
        vector<Tile> pan,tiles;
        vector<Refill> full,compressed;
        vector<int> order,requests;
        vector<SolveTask> packed;
        if(e->indices){
            full.resize(p.panels.size());
            OK(cudaMemcpy(full.data(),e->panelJobs,full.size()*sizeof(Refill),cudaMemcpyDeviceToHost));
        }
        for(int l=0;l<f.cut;l++){
            Batch b=p.batches[l];
            int hp=(int)pan.size(),tp=(int)tiles.size();
            for(int j=b.panels;j<b.end;j++)if(f.owner[p.panels[j].node]==id){
                pan.push_back(p.panels[j]);if(!full.empty())compressed.push_back(full[j]);
            }
            for(int j=b.tiles;j<b.last;j++)if(f.owner[p.tiles[j].node]==id)tiles.push_back(p.tiles[j]);
            ptr.push_back(packed.size());optr.push_back(order.size());
            for(int j=b.begin;j<b.finish;j++){
                int h=p.order[j];if(f.owner[h]!=id)continue;
                auto z=p.nodes[h];order.push_back(h);
                for(int r=0;r<z.s;r++)packed.push_back({z.out+r,z.ci,z.w,z.s==1?1:16,p.q[z.start+r]});
                if(id)for(int j0=0;j0<z.w-1;j0++){
                    int u=p.cols[z.ci+j0];
                    if(p.nodes[f.node[u]].level>=f.cut)requests.push_back(p.q[u]);
                }
            }
            b.panels=hp;b.end=pan.size();b.tiles=tp;b.last=tiles.size();selected.push_back(b);
        }
        ptr.push_back(packed.size());optr.push_back(order.size());
        c.panels=e->put(pan);c.tiles=e->put(tiles);c.order=e->put(order);c.packed=e->put(packed);
        if(!compressed.empty())flat=e->put(compressed);
        if(id){
            vector<int> cells,out;
            f.boundary(p,id,cells,out);
            sort(requests.begin(),requests.end());requests.erase(unique(requests.begin(),requests.end()),requests.end());
            nkeys=cells.size();nsol=out.size();nwant=requests.size();
            key=e->put(cells);placed=e->put(out);want=e->put(requests);
            OK(cudaEventCreateWithFlags(&end,cudaEventDisableTiming));
        }
        printf("branch worker=%d pivots=%zu panels=%zu tiles=%zu schur=%d request=%d send=%d\n",id,packed.size(),pan.size(),tiles.size(),nkeys,nwant,nsol);
    }
    void down(){
        auto s=e->stream;auto &p=*e->h;
        for(int l=int(selected.size())-1;l>=0;l--){
            if(ptr[l]==ptr[l+1])continue;
            Batch b=selected[l];
            Node z=p.nodes[p.order[b.begin]];
            if(b.finish==b.begin+1&&z.s>1)singleBack<256><<<(z.s+3)/4,256,0,s>>>(c,z);
            else if(e->groupMode&&(e->groupFlags[l]&e->groupMode&4))
                groupBack<<<4*(optr[l+1]-optr[l]),256,0,s>>>(c,optr[l]);
            else packedBack<<<(ptr[l+1]-ptr[l]+3)/4,128,0,s>>>(c,ptr[l],ptr[l+1]);
        }
    }
};
struct BranchEngine : Engine {
    int ng=1,fallback=0;
    Parts f;
    Slice slices[8];
    cudaEvent_t beginFork=nullptr,reverseFork=nullptr;
    void init(Plan&p,int m,bool graph,int version,const int*ap,const int*ai,const vector<double>&scale,bool rescue){
        ng=tune("PEERS",1);int num;OK(cudaGetDeviceCount(&num));
        require(graph&&ng>=1&&ng<=min(num,8)&&!rescue,"branch mode");
        Engine::init(p,m,ng==1,version,ap,ai,scale,rescue);
        if(ng==1)return;
        require(guard&&g.packed&&solo&&soloBack&&!suffix,"branch assumptions");
        f.build(p,ng,int(p.batches.size())-bandDepth);
        OK(cudaEventCreateWithFlags(&beginFork,cudaEventDisableTiming));
        OK(cudaEventCreateWithFlags(&reverseFork,cudaEventDisableTiming));
        for(int i=0;i<ng;i++){
            Engine *ep=this;
            if(i){
                OK(cudaSetDevice(0));OK(cudaDeviceEnablePeerAccess(i,0));
                OK(cudaSetDevice(i));OK(cudaDeviceEnablePeerAccess(0,0));
                ep=new Engine;ep->init(p,m,false,version,ap,ai,scale,rescue);
            }
            slices[i].build(ep,i,f);
            OK(cudaDeviceSynchronize());
        }
        int panels=0,tiles=0,pivots=0;
        for(int i=0;i<ng;i++){
            auto &q=slices[i];panels+=q.selected.back().end;tiles+=q.selected.back().last;pivots+=q.ptr.back();
        }
        require(panels==p.batches[f.cut-1].end&&tiles==p.batches[f.cut-1].last&&pivots==levelPtr[f.cut],"lossless partition");
        OK(cudaSetDevice(0));
        cudaGraph_t cap;
        OK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
        branches(nullptr);
        OK(cudaStreamEndCapture(stream,&cap));OK(cudaGraphInstantiate(&exec,cap,0ULL));OK(cudaGraphDestroy(cap));
    }
    void branches(cudaEvent_t *ev){
        OK(cudaEventRecord(beginFork,stream));
        if(ev)OK(cudaEventRecord(ev[0],stream));
        for(int i=0;i<ng;i++){
            auto &v=slices[i];auto e=v.e;auto s=e->stream;
            if(i){
                OK(cudaSetDevice(i));OK(cudaStreamWaitEvent(s,beginFork));
                // Copy the updated inputs once. No cross-device reads in the
                // elimination loop. All factors and updates are device-local.
                OK(cudaMemcpyPeerAsync(e->g.a,i,g.a,0,size_t(inputSize)*8,s));
                OK(cudaMemcpyPeerAsync(e->g.b,i,g.b,0,size_t(g.n)*8,s));
            }
            e->inputPart();
            if(v.nkeys)clearSchur<<<(v.nkeys+255)/256,256,0,s>>>(v.c.mat,v.key,v.nkeys);
            e->forwardPart(v.c,v.flat,v.selected,0,f.cut);
            if(i)OK(cudaEventRecord(v.end,s));
        }
        OK(cudaSetDevice(0));
        for(int i=1;i<ng;i++){
            auto &v=slices[i];OK(cudaStreamWaitEvent(stream,v.end));
            if(v.nkeys)sumSchur<<<(v.nkeys+255)/256,256,0,stream>>>(g.mat,v.c.mat,v.key,v.nkeys);
        }
        if(ev)OK(cudaEventRecord(ev[1],stream));
        forwardPart(g,panelJobs,h->batches,f.cut,h->batches.size());
        backward(g,f.cut);
        if(ev)OK(cudaEventRecord(ev[2],stream));
        OK(cudaEventRecord(reverseFork,stream));
        slices[0].down();
        for(int i=1;i<ng;i++){
            auto &v=slices[i];auto s=v.e->stream;
            OK(cudaSetDevice(i));OK(cudaStreamWaitEvent(s,reverseFork));
            if(v.nwant)sendSolution<<<(v.nwant+255)/256,256,0,s>>>(v.c.x,g.x,v.want,v.nwant);
            v.down();
            if(v.nsol)sendSolution<<<(v.nsol+255)/256,256,0,s>>>(g.x,v.c.x,v.placed,v.nsol);
            OK(cudaEventRecord(v.end,s));
        }
        OK(cudaSetDevice(0));
        for(int i=1;i<ng;i++){
            auto &v=slices[i];OK(cudaStreamWaitEvent(stream,v.end));
            receiveError<<<1,1,0,stream>>>(g.fail,v.c.fail);
        }
        if(ev)OK(cudaEventRecord(ev[3],stream));
        if(dc)restoreColumns<<<(g.n+255)/256,256,0,stream>>>(g.x,dc,g.n);
        residual();OK(cudaGetLastError());
        if(ev)OK(cudaEventRecord(ev[4],stream));
    }
    void solve(const double*a,int m,const double*b,double*x,bool io,cudaEvent_t *ev=nullptr){
        if(ng==1){Engine::solve(a,m,b,x,io,ev);return;}
        if(io){
            OK(cudaMemcpyAsync(g.a,a,8ULL*m,cudaMemcpyHostToDevice,stream));
            OK(cudaMemcpyAsync(g.b,b,8ULL*g.n,cudaMemcpyHostToDevice,stream));
        }
        if(ev)branches(ev);
        else OK(cudaGraphLaunch(exec,stream));
        if(io)OK(cudaMemcpyAsync(x,g.x,8ULL*g.n,cudaMemcpyDeviceToHost,stream));
        int st[2];OK(cudaMemcpyAsync(st,g.fail,8,cudaMemcpyDeviceToHost,stream));
        OK(cudaStreamSynchronize(stream));calls++;
        // All branch factors are local. Recover through the unmodified full
        // single-device solver when a guard requests iterative refinement.
        if(st[0]||st[1]||forceIr){
            auto saved=exec;exec=nullptr;fallback++;
            Engine::solve(a,m,b,x,false);exec=saved;if(io)read(x);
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
        cudaEventDestroy(beginFork);cudaEventDestroy(reverseFork);
        for(int i=1;i<ng;i++){
            cudaSetDevice(i);cudaEventDestroy(slices[i].end);delete slices[i].e;
        }
        cudaSetDevice(0);
    }
};
