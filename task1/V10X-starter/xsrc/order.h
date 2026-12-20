#pragma once
#include "reduce.h"
// Use the public 32-bit AMD and METIS ABI. The numeric solver is independent.
extern "C" int amd_order(int,const int*,const int*,int*,double*,double*);
extern "C" int METIS_NodeND(int*,int*,int*,int*,int*,int*,int*);
extern "C" int METIS_SetDefaultOptions(int*);
#include "cost.h"
static int tune(const char* name,int init){
    const char *x=getenv(name);return x?atoi(x):init;
}
struct DirectedOrdering{
    int coreSize=0,sinks=0,sources=0,kept=0;
    // Non-recursive Tarjan SCC in the graph of real row-to-column matches.
    // Completion order is sink-first in the condensation DAG.
    void split(int n,const int*ap,const int*ai,const vector<int>&match,
               vector<int>&fringe,vector<int>&core){
        vector<int> inv(n),ids(n,-1),low(n),active,path,next(n),component(n,-1),sizes;
        for(int i=0;i<n;i++)inv[match[i]]=i;
        int counter=0;
        auto enter=[&](int x){
            ids[x]=low[x]=counter++;active.push_back(x);path.push_back(x);next[x]=ap[x];
        };
        for(int i=0;i<n;i++)if(ids[i]<0){
            enter(i);
            while(!path.empty()){
                int r=path.back();
                if(next[r]<ap[r+1]){
                    int t=inv[ai[next[r]++]];
                    if(ids[t]==-1)enter(t);
                    else if(component[t]==-1)low[r]=min(low[r],ids[t]);
                }else{
                    if(low[r]==ids[r]){
                        int z,sz=0;
                        do{z=active.back();active.pop_back();component[z]=sizes.size();sz++;}while(z!=r);
                        sizes.push_back(sz);
                    }
                    path.pop_back();
                    if(!path.empty())low[path.back()]=min(low[path.back()],low[r]);
                }
            }
        }
        int center=max_element(sizes.begin(),sizes.end())-sizes.begin();
        vector<int> ptr(sizes.size()+1),idsByComponent(n);
        for(size_t i=0;i<sizes.size();i++)ptr[i+1]=ptr[i]+sizes[i];
        auto off=ptr;
        for(int i=0;i<n;i++)idsByComponent[off[component[i]]++]=i;
        coreSize=sizes[center];sinks=ptr[center];sources=n-sinks-coreSize;
        for(int t=0;t<sinks;t++)fringe.push_back(idsByComponent[t]);
        for(int t=n-1;t>=n-sources;t--)fringe.push_back(idsByComponent[t]);
        core.assign(idsByComponent.begin()+sinks,idsByComponent.end()-sources);
        printf("scc count=%zu pre=%d post=%d core=%d\n",sizes.size(),sinks,sources,coreSize);
    }
    static void amdOrder(vector<int>&rp,vector<int>&col,vector<int>&o){
        if(o.size()<2||col.empty()){iota(o.begin(),o.end(),0);return;}
        double control[5]={10.,1.,0.,0.,0.};
        if(getenv("AMD_DENSE"))control[0]=atof(getenv("AMD_DENSE"));
        control[1]=tune("AGGRESSIVE",1);
        require(amd_order(int(o.size()),rp.data(),col.data(),o.data(),control,nullptr)>=0,"AMD");
    }
    static void metisOrder(const vector<int>&rp,const vector<int>&col,vector<int>&o){
        int n=o.size();
        if(n<2||col.empty()){iota(o.begin(),o.end(),0);return;}
        vector<int> ptr(n+1),tr(n+1),at(col.size()),edges;
        for(int j:col)tr[j+1]++;
        partial_sum(tr.begin(),tr.end(),tr.begin());auto off=tr;
        for(int i=0;i<n;i++)for(int k=rp[i];k<rp[i+1];k++)at[off[col[k]]++]=i;
        edges.resize(col.size()*2);
        for(int i=0;i<n;i++)ptr[i+1]=set_union(col.begin()+rp[i],col.begin()+rp[i+1],
                       at.begin()+tr[i],at.begin()+tr[i+1],edges.begin()+ptr[i])-edges.begin();
        int opts[40];METIS_SetDefaultOptions(opts);
        opts[8]=tune("ND_SEED",1); // METIS_OPTION_SEED
        vector<int> inv(n);
        require(METIS_NodeND(&n,ptr.data(),edges.data(),nullptr,opts,o.data(),inv.data())==1,"METIS");
    }
    // All returned permutations are new -> original.
    void make(int n,const int*ap,const int*ai,const vector<int>&match,const char*policy,
              int limit,int kind,vector<int>&p,vector<int>&q,int tail=0,int thr=8,bool adaptive=false){
        bool peel=strcmp(policy,"amd")&&strcmp(policy,"metis")&&strcmp(policy,"unpeeled");
        bool nd=!strcmp(policy,"metis")||!strcmp(policy,"sccnd")||!strcmp(policy,"rednd");
        bool reduce=!strcmp(policy,"red")||!strcmp(policy,"rednd")||!strcmp(policy,"unpeeled");
        vector<int> core;
        if(peel)split(n,ap,ai,match,p,core);
        else{core.resize(n);iota(core.begin(),core.end(),0);}
        vector<int> rp,col;
        double start=now();
        if(reduce){
            SchurOrder s;
            s.init(n,ap,ai,match.data(),core);s.run(limit,kind,tune("MIN_DROP",8));
            s.residual(rp,col);
            p.insert(p.end(),s.prefix.begin(),s.prefix.end());
            core.swap(s.live);
        }else{
            vector<int> inv(n,-1);
            for(size_t j=0;j<core.size();j++)inv[match[core[j]]]=j;
            rp.push_back(0);col.reserve(ap[n]);
            for(int i:core){
                for(int z=ap[i];z<ap[i+1];z++){
                    int j=inv[ai[z]];
                    if(j>=0&&j!=int(rp.size())-1)col.push_back(j);
                }
                sort(col.begin()+rp.back(),col.end());
                rp.push_back(col.size());
            }
        }
        double t=now();
        kept=core.size();
        vector<int> o(core.size());
        int select=tune("PORTFOLIO",0),pick=tune("ALT",-1);
        bool safe=adaptive&&!getenv("PORTFOLIO")&&pick<0&&col.size()<=1600000;
        require(select>=0&&select<=32&&pick>=-1&&pick<=4095,"candidate options");
        if(nd)metisOrder(rp,col,o);
        else if(reduce&&(safe||pick>=0||select>0)&&kept>=2&&kept<=24000&&!col.empty())
            OrderCandidate::select(rp,col,o,pick>=0?1:select,pick,tail,thr,safe);
        else amdOrder(rp,col,o);
        for(int j:o)p.push_back(core[j]);
        q.resize(n);
        require(int(p.size())==n,"permutation length");
        for(int i=0;i<n;i++)q[i]=match[p[i]];
        printf("ordering method=%s kind=%d limit=%d kept=%d edges=%zu reduce_ms=%.4f last_ms=%.4f\n",
                policy,kind,limit,kept,col.size(),t-start,now()-t);
    }
};
