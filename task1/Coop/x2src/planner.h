#pragma once
#include "layout.h"
#include "direct.h"
#ifdef FRONT_ONLY
using ICktSo=void*;
#endif
struct Plan {
    int n,nz,depth,denseBase=0,symbolicNz=0;
    int64_t work=0,padded=0,scalar=0,block_products=0;
    vector<Node> nodes;
    vector<Tile> panels,tiles;
    vector<Batch> batches;
    vector<int> rp,col,source,p,q,diag,li,ui,rows,cols,dst,order;
    int numblocks=0,forced=0;
    size_t ntarget=0;
    bool deviceMap=false;
    vector<Tile> placement;
    using Edge=pair<int,int>;
    void create(int count,const int *ap,const int *ai,ICktSo s,const long long *op,int version,int threshold,int tail,bool generate,DirectPattern *d=nullptr){
        n=count;
        vector<size_t> lp,up;
        vector<int> l,u;
        if(d){
            p.swap(d->p);q.swap(d->q);lp.swap(d->lp);up.swap(d->up);l.swap(d->l);u.swap(d->u);
        }else{
#ifndef FRONT_ONLY
            require(op[5]+op[6]<INT_MAX-2*n,"large index");
            lp.resize(n+1);up.resize(n+1);p.resize(n);q.resize(n);
            l.resize(op[5]);u.resize(op[6]);
            OK(CKTSO_ExtractFactors(s,lp.data(),l.data(),nullptr,up.data(),u.data(),nullptr,p.data(),q.data(),nullptr,nullptr));
#else
            require(false,"only supplied patterns can be inspected here");
#endif
        }
        vector<int> lc(n+1),lr(l.size()-n),inv(n),id(n);
        for(int i=0;i<n;i++){inv[q[i]]=i;for(size_t z=lp[i];z<lp[i+1]-1;z++)lc[l[z]+1]++;}
        partial_sum(lc.begin(),lc.end(),lc.begin());
        auto cursor=lc;
        for(int i=0;i<n;i++)for(size_t z=lp[i];z<lp[i+1]-1;z++)lr[cursor[l[z]]++]=i;
        int max_in=0,hot=0;
        for(int i=0;i<n;i++){
            work+=int64_t(lc[i+1]-lc[i])*(up[i+1]-up[i]);
            max_in=max(max_in,int(lp[i+1]-lp[i])-1);
            if(lp[i+1]-lp[i]>8192)hot++;
        }
        rp.resize(n+1);
        for(int i=0;i<=n;i++)rp[i]=lp[i]+up[i];
        symbolicNz=rp[n];
        denseBase=n;
        if(version>=10 && tail>0 && !getenv("NO_RECT")){
            // Keep the original sparse L columns before the boundary. Only
            // the suffix of each late CSR row gets a fixed-stride address.
            int requested=getenv("STORAGE")?atoi(getenv("STORAGE")):tail;
            if(requested<0){
                // Largest suffix under a cap on extra entries. Keep the block
                // partition independent from the address calculation.
                requested=tail;
                for(int t=tail+256;t<=min(n,4096);t+=256){
                    long long ex=1LL*t*t;
                    for(int i=n-t;i<n;i++){
                        size_t j=lower_bound(l.begin()+lp[i],l.begin()+lp[i+1],n-t)-l.begin();
                        ex-=lp[i+1]-j+up[i+1]-up[i];
                    }
                    if(ex>1LL*symbolicNz/2)break;
                    requested=t;
                }
            }
            int width=min(n,min(requested,16384));
            int base=n-width;
            vector<int> cuts(width);
            long long occupied=0;
            for(int i=base;i<n;i++){
                int before=lower_bound(l.begin()+lp[i],l.begin()+lp[i+1],base)-l.begin()-lp[i];
                cuts[i-base]=before;
                occupied+=rp[i+1]-rp[i]-before;
            }
            if(width>0&&(occupied*6>=int64_t(width)*width||getenv("FORCE_RECT"))){
                require(int64_t(rp[n])+int64_t(width)*width<INT_MAX-n,"suffix capacity");
                denseBase=base;
                for(int i=base;i<n;i++)rp[i+1]=rp[i]+cuts[i-base]+width;
            }
        }
        nz=rp[n];col.resize(nz);source.assign(nz,-1);
        #pragma omp parallel
        {
            vector<int> pos(n,-1);
            #pragma omp for schedule(dynamic,256)
            for(int i=0;i<n;i++){
                int at=rp[i];
                if(i<denseBase){
                    for(size_t z=lp[i];z<lp[i+1];z++){pos[l[z]]=at;col[at++]=l[z];}
                    for(size_t z=up[i];z<up[i+1];z++){pos[u[z]]=at;col[at++]=u[z];}
                }else{
                    for(size_t z=lp[i];z<lp[i+1]&&l[z]<denseBase;z++){pos[l[z]]=at;col[at++]=l[z];}
                    for(int j=denseBase;j<n;j++){pos[j]=at;col[at++]=j;}
                }
                for(int z=ap[p[i]];z<ap[p[i]+1];z++){
                    int k=pos[inv[ai[z]]];
                    require(k>=rp[i]&&k<rp[i+1]&&col[k]==inv[ai[z]],"input outside structure");
                    source[k]=z;
                }
            }
        }
        auto degree=[&](int i){return int(up[i+1]-up[i])+lc[i+1]-lc[i];};
        // Merge consecutive pivots only inside the productive region.
        // V6 can regularize the trailing core, including short rows between dense panels.
        for(int i=0;i<n;){
            int size=1;
            bool force=version>=6 && i>=n-tail;
            if(force){size=min(16,n-i);forced+=size;}
            else if(degree(i)>=threshold){
                for(;size<16 && i+size<n;size++){
                    int j=i+size,k=j-1;
                    bool coupled=(up[k]!=up[k+1]&&u[up[k]]==j)||(lc[k]!=lc[k+1]&&lr[lc[k]]==j);
                    if(degree(j)<threshold/2 || !coupled)break;
                }
            }
            if(!force&&size<3)size=1;
            for(int k=i;k<i+size;k++)id[k]=nodes.size();
            Node z{};z.start=i;z.s=size;nodes.push_back(z);i+=size;
        }
        vector<int> markR(n,-1),markC(n,-1);
        int64_t dstsize=0,lcount=0,ucount=0,implicit=0,segments=0;
        const long long segmentAt=getenv("SEGMENT_AT")?atoll(getenv("SEGMENT_AT")):1200000000LL;
        const long long mapLimit=getenv("MAP_LIMIT")?atoll(getenv("MAP_LIMIT")):12500000000LL;
        require(segmentAt>=0&&segmentAt<=INT_MAX&&mapLimit>0&&mapLimit<=24000000000LL,"map bounds");
        depth=0;
        vector<int> R,T;
        for(int h=0;h<int(nodes.size());h++){
            Node &z=nodes[h];int end=z.start+z.s;
            R.clear();T.clear();
            for(int k=z.start;k<end;k++){
                for(int j=lc[k];j<lc[k+1];j++){
                    int a=lr[j];if(a>=end&&markR[a]!=h){R.push_back(a);markR[a]=h;}
                }
                for(size_t j=up[k];j<up[k+1];j++){
                    int a=u[j];if(a>=end&&markC[a]!=h){T.push_back(a);markC[a]=h;}
                }
            }
            if(z.s>1){sort(R.begin(),R.end());sort(T.begin(),T.end());numblocks++;}
            for(auto a:R)nodes[id[a]].level=max(nodes[id[a]].level,z.level+1);
            for(auto a:T)nodes[id[a]].level=max(nodes[id[a]].level,z.level+1);
            depth=max(depth,z.level+1);
            z.m=R.size();z.w=T.size()+1;z.ri=rows.size();z.ci=cols.size();
            rows.insert(rows.end(),R.begin(),R.end());cols.insert(cols.end(),T.begin(),T.end());cols.push_back(n);
            int k=z.s==1?1:16;
            z.left=lcount;z.out=ucount;z.diag=diag.size();
            diag.resize(diag.size()+k*k,-1);
            lcount+=int64_t(k)*z.m;ucount+=int64_t(k)*z.w;
            if(k>1&&z.start>=denseBase){
                z.scatter=-1;implicit+=int64_t(z.m)*z.w;
            }else{
                require(int64_t(z.m)*z.w<=INT_MAX-1024,"single node map capacity");
                if(dstsize>=segmentAt){
                    dstsize=(dstsize+31)&~31LL;z.scatter=-2-int(dstsize>>5);segments++;
                }else z.scatter=int(dstsize);
                dstsize+=int64_t(z.m)*z.w;
            }
            if(k==1)scalar+=int64_t(z.m)*z.w;
            else {
                padded+=int64_t((z.m+15)/16)*((z.w+15)/16)*4096;
                block_products+=int64_t(z.m)*z.w*k;
            }
            require(dstsize<=mapLimit && lcount<INT_MAX && ucount<INT_MAX,"plan budget");
        }
        printf("shape n=%d lu=%d useful=%lld max_in=%d hubs=%d nodes=%zu blocks=%d levels=%d forced=%d targets=%lld left=%lld out=%lld scalar=%lld blocked=%lld padded=%lld\n",
          n,symbolicNz,(long long)work,max_in,hot,nodes.size(),numblocks,depth,forced,(long long)dstsize,(long long)lcount,(long long)ucount,
          (long long)scalar,(long long)block_products,(long long)padded);
        printf("layout stored=%d rect=%d implicit=%lld segmented=%lld\n",nz,n-denseBase,(long long)implicit,(long long)segments);
        if(getenv("DUMP_PLAN")){
            FILE *f=fopen(getenv("DUMP_PLAN"),"wb");require(f!=nullptr,"dump");
            fwrite(nodes.data(),sizeof(Node),nodes.size(),f);fclose(f);
        }
        if(!generate)return;
        li.assign(lcount,-1);ui.assign(ucount,-1);
        ntarget=size_t(dstsize);
        deviceMap=version>=7 && !getenv("CPU_MAP");
        if(!deviceMap)dst.resize(dstsize);
        else{
            for(int h=0;h<int(nodes.size());h++)if(nodes[h].scatter!=-1)
                for(int i=0;i<nodes[h].m*nodes[h].w;i+=1024)placement.push_back({h,i});
        }
        // CSR inverse for (target row -> contributing panels), one sparse accumulator per CPU thread.
        vector<int> offset(n+1);
        for(int a:rows)offset[a+1]++;
        partial_sum(offset.begin(),offset.end(),offset.begin());
        vector<Edge> producers(rows.size());cursor=offset;
        for(int h=0;h<int(nodes.size());h++){
            auto z=nodes[h];
            for(int j=0;j<z.m;j++){int i=rows[z.ri+j];producers[cursor[i]++]={h,j};}
        }
        #pragma omp parallel
        {
            vector<int> pos(n,-1);
            #pragma omp for schedule(dynamic,64)
            for(int i=0;i<n;i++){
                int start=rp[i],stop=rp[i+1];
                for(int j=start;j<stop;j++)pos[col[j]]=j;
                auto index=[&](int c){if(c==n)return nz+i; int j=pos[c];return (j>=start&&j<stop)?j:-1;};
                auto z=nodes[id[i]];int s=z.s>1?16:1;
                for(int t=0;t<z.s;t++)diag[z.diag+t*s+i-z.start]=index(z.start+t);
                for(int t=0;t<z.w;t++)ui[z.out+t*s+i-z.start]=index(cols[z.ci+t]);
                for(int f=offset[i];f<offset[i+1];f++){
                    auto [h,a]=producers[f];auto g=nodes[h];int k=g.s>1?16:1;
                    for(int b=0;b<g.s;b++)li[g.left+a*k+b]=index(g.start+b);
                    if(!deviceMap&&g.scatter!=-1)for(int b=0;b<g.w;b++)dst[mapBase(g.scatter)+a*g.w+b]=index(cols[g.ci+b]);
                }
            }
        }
        vector<vector<int>> group(depth);
        for(int h=0;h<int(nodes.size());h++)group[nodes[h].level].push_back(h);
        for(auto &v:group){
            Batch b{};b.begin=order.size();b.panels=panels.size();b.tiles=tiles.size();
            for(int h:v){
                const Node &z=nodes[h];order.push_back(h);
                if(z.s==1){
                    panels.push_back({h,0});
                    if(int64_t(z.m)*z.w>512)for(int i=0;i<z.m*z.w;i+=256)tiles.push_back({h,i});
                }else{
                    for(int i=0;i<max(z.m,z.w);i+=16)panels.push_back({h,i});
                    for(int i=0;i<(z.m+15)/16*((z.w+15)/16);i++)tiles.push_back({h,i});
                }
            }
            b.finish=order.size();b.end=panels.size();b.last=tiles.size();batches.push_back(b);
        }
        printf("schedule panel_warps=%zu tile_warps=%zu\n",panels.size(),tiles.size());
    }
};
