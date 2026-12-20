#pragma once
#include <queue>
// Min-cost transversal on nonzero values, with costs -log(|a_ij|).
// Dual variables are maintained explicitly. On success each selected edge
// is tight and the dual is feasible up to the reported roundoff.
struct WeightedMatching{
    int precondition=0;
    vector<double> u,v;
    long long scans=0;int searches=0,changes=0;
    bool solve(int n,const int*ap,const int*ai,const double*a,vector<int>&match,bool audit=false){
        const double inf=1.e100;
        vector<double> cost(ap[n]);
        u.assign(n,inf);v.assign(n,inf);
        vector<int> owner(n,-1),perm(n),freq(n),length(n);
        match.assign(n,-1);
        #pragma omp parallel for schedule(static)
        for(int i=0;i<n;i++){
            double m=inf;
            for(int k=ap[i];k<ap[i+1];k++){
                double w=a[k]!=0.?-log(abs(a[k])):inf;cost[k]=w;
                if(w<inf)length[i]++;
                m=min(m,w);
            }
            u[i]=m;
        }
        for(int i=0;i<n;i++){
            if(u[i]>=inf)return false;
            for(int k=ap[i];k<ap[i+1];k++){
                int j=ai[k];v[j]=min(v[j],cost[k]-u[i]);
            }
        }
        for(int j=0;j<n;j++)if(v[j]>=inf)return false;
        // Process singleton rows first. Prefer a tight column that has few
        // other equality edges, reducing the number of augmenting searches.
        vector<int> cnt(n+2);
        for(int i=0;i<n;i++){
            cnt[length[i]+1]++;
            for(int k=ap[i];k<ap[i+1];k++)
                if(cost[k]-u[i]<=v[ai[k]]+2.e-14)freq[ai[k]]++;
        }
        partial_sum(cnt.begin(),cnt.end(),cnt.begin());
        for(int i=0;i<n;i++)perm[cnt[length[i]]++]=i;
        for(int i:perm){
            int best=-1,score=INT_MAX;
            for(int k=ap[i];k<ap[i+1];k++){
                int j=ai[k];
                if(cost[k]-u[i]>v[j]+2.e-14)continue;
                if(owner[j]<0&&freq[j]<score){best=j;score=freq[j];}
                freq[j]--;
            }
            if(best>=0){owner[best]=i;match[i]=best;}
        }
        using Candidate=pair<double,int>;
        vector<Candidate> heap;
        vector<double> dist(n,inf);
        vector<int> pred(n),settled,touched;
        vector<unsigned char> done(n,0);
        // Grow a maximal set of vertex-disjoint shortest tight paths, then
        // perform ONE dual ascent from all unmatched rows. The sequential
        // search below remains valid after every complete or partial phase.
        int free0=count(match.begin(),match.end(),-1);
        int defaultPasses=precondition==1?4:0;
        int limit=getenv("BULK_MATCH")?atoi(getenv("BULK_MATCH")):defaultPasses;
        if(limit>0&&free0>0){
            const double eps=2.e-12;
            vector<int> label(n),ptr(n),seq,queue;
            vector<int> roots;roots.reserve(free0);
            for(int i:perm)if(match[i]<0)roots.push_back(i);
            long long bfs=0,dij=0;
            int rounds=0,phases=0;
            double t0=now();
            auto slack=[&](int i,int k){return (cost[k]-u[i])-v[ai[k]];};
            auto stage=[&](){
                fill(label.begin(),label.end(),-1);
                queue.clear(); int last=n;
                for(int i:roots){label[i]=0;queue.push_back(i);}
                for(size_t p=0;p<queue.size();p++){
                    int i=queue[p],lv=label[i];
                    if(lv>last)break;
                    ptr[i]=ap[i];
                    for(int k=ap[i];k<ap[i+1];k++){
                        bfs++;
                        if(slack(i,k)>eps)continue;
                        int y=owner[ai[k]];
                        if(y<0){last=lv;break;}
                        if(lv<last&&label[y]<0){
                            label[y]=lv+1;queue.push_back(y);
                        }
                    }
                }
                if(last==n)return 0;
                int progress=0;
                for(int start:roots){
                    seq.clear();seq.push_back(start);
                    while(!seq.empty()){
                        int i=seq.back(),go=-1,target=-1;
                        while(ptr[i]<ap[i+1]){
                            int k=ptr[i]++;bfs++;
                            if(slack(i,k)>eps)continue;
                            int j=ai[k],other=owner[j];
                            if(other<0){
                                if(label[i]==last){target=j;break;}
                            }else if(label[i]<last&&label[other]==label[i]+1){
                                go=other;break;
                            }
                        }
                        if(target>=0){
                            while(!seq.empty()){
                                int v=seq.back();seq.pop_back();label[v]=-1;
                                int old=match[v];owner[target]=v;match[v]=target;target=old;changes++;
                            }
                            progress++;break;
                        }
                        if(go>=0)seq.push_back(go);
                        else{label[i]=-1;seq.pop_back();}
                    }
                }
                return progress;
            };
            while(!roots.empty()){
                int count=stage();
                if(count>0){
                    phases++;
                    roots.erase(remove_if(roots.begin(),roots.end(),[&](int i){return match[i]>=0;}),roots.end());
                    // Isolated or nearly unique residual costs favour one-root paths.
                    if(roots.size()<max(4,n/32768)||phases>=96)break;
                    continue;
                }
                if(rounds==limit||roots.size()<max(4,n/16384))break;
                rounds++;
                // Nonnegative reduced costs on unmatched arcs. Matched
                // reverse arcs are tight. Contract each reverse arc in Dijkstra.
                heap.clear();settled.clear();touched.clear();
                double D=inf;
                auto visit=[&](int i,double d){
                    for(int k=ap[i];k<ap[i+1];k++){
                        int j=ai[k];
                        if(done[j]||cost[k]>=inf)continue;
                        dij++;
                        double nd=d+max(0.,slack(i,k));
                        if(nd>=D||nd>=dist[j])continue;
                        if(dist[j]>=inf)touched.push_back(j);
                        dist[j]=nd;
                        if(owner[j]<0){D=nd;continue;}
                        heap.emplace_back(nd,j);
                        push_heap(heap.begin(),heap.end(),greater<Candidate>());
                    }
                };
                for(int x:roots)visit(x,0.);
                while(!heap.empty()&&heap.front().first<D){
                    pop_heap(heap.begin(),heap.end(),greater<Candidate>());
                    auto [dd,j]=heap.back();heap.pop_back();
                    if(done[j]||dd>dist[j])continue;
                    done[j]=1;settled.push_back(j);visit(owner[j],dd);
                }
                if(D>=inf)return false;
                for(int x:roots)u[x]+=D;
                for(int j:settled){double inc=D-dist[j];u[owner[j]]+=inc;v[j]-=inc;done[j]=0;}
                for(int j:touched)dist[j]=inf;
                if(D<1e-15)break;
            }
            printf("batch initial=%d remaining=%zu waves=%d shifts=%d bfs=%lld dijkstra=%lld elapsed_ms=%.6f\n",
                   free0,roots.size(),phases,rounds,bfs,dij,now()-t0);
            // Insist on primal-dual agreement even outside a diagnostic run.
            audit=true;
        }

        // Epsilon-scaling auction as a warm start only. Every remaining
        // non-tight edge is unmatched before exact shortest augmenting paths.
        int initial=count(match.begin(),match.end(),-1);
        int active=precondition==2;
        if(getenv("WARM_BID"))active=atoi(getenv("WARM_BID"));
        if(active>0&&initial){
            double before=now(); auto oldU=u,oldV=v; auto oldMatch=match,oldOwner=owner;
            using Item=pair<double,int>;
            vector<int> queue,hi(n,-1);
            vector<vector<Item>> pools;
            vector<double> best(n);
            int bound=getenv("WIDE_ROW")?atoi(getenv("WIDE_ROW")):512;
            for(int i=0;i<n;i++)if(length[i]>=bound){
                hi[i]=int(pools.size());pools.emplace_back();
                auto&h=pools.back();h.reserve(length[i]);
                for(int k=ap[i];k<ap[i+1];k++)if(cost[k]<inf)h.emplace_back(cost[k]-v[ai[k]],k);
                make_heap(h.begin(),h.end(),greater<Item>());
            }
            long long bids=0,visits=0,repairs=0;
            int phases=0;
            // Prices -v[j] only rise. Old heap keys remain lower bounds.
            auto update=[&](vector<Item>&h){
                while(!h.empty()){
                    auto [x,k]=h.front();double exact=cost[k]-v[ai[k]];
                    if(exact==x)break;
                    pop_heap(h.begin(),h.end(),greater<Item>());
                    h.back().first=exact;push_heap(h.begin(),h.end(),greater<Item>());repairs++;
                }
            };
            auto seed=[&](double eps){
                queue.clear();
                for(int i:perm){
                    if(match[i]<0){queue.push_back(i);continue;}
                    double minval=inf,chosen=inf;
                    for(int k=ap[i];k<ap[i+1];k++){
                        double w=cost[k]-v[ai[k]];
                        minval=min(minval,w);
                        if(ai[k]==match[i])chosen=w;
                    }
                    u[i]=minval;
                    if(chosen-minval>eps){owner[match[i]]=-1;match[i]=-1;queue.push_back(i);}
                }
            };
            bool limited=false;
            int divisor=getenv("DIVISOR")?atoi(getenv("DIVISOR")):8;
            divisor=max(2,min(divisor,256));
            double eps=1.;
            while(true){
                eps=max(1.e-13,eps/divisor);seed(eps);
                int demand=int(queue.size());
                long long old=bids;
                for(size_t it=0;it<queue.size();it++){
                    int i=queue[it],which=-1;
                    if(match[i]>=0)continue;
                    if(bids-old>12LL*n||bids>75LL*n||visits+repairs>300LL*(n+ap[n])){
                        limited=true;break;
                    }
                    double first=inf,second=inf;
                    if(hi[i]<0){
                        visits+=length[i];
                        for(int k=ap[i];k<ap[i+1];k++){
                            double w=cost[k]-v[ai[k]];
                            if(w<first){second=first;first=w;which=k;}
                            else second=min(second,w);
                        }
                    }else{
                        auto&h=pools[hi[i]];update(h);
                        first=h.front().first;which=h.front().second;
                        pop_heap(h.begin(),h.end(),greater<Item>());h.pop_back();update(h);
                        if(!h.empty())second=h.front().first;
                        h.emplace_back(first,which);push_heap(h.begin(),h.end(),greater<Item>());
                    }
                    if(first>=inf||which<0)return false;
                    int j=ai[which];int oldrow=owner[j];
                    if(oldrow>=0){match[oldrow]=-1;queue.push_back(oldrow);}
                    owner[j]=i;match[i]=j;bids++;
                    double delta=second>=inf?1.:second-first+eps;
                    v[j]=min(v[j]-delta,nextafter(v[j],-INFINITY));
                }
                phases++;
                if(getenv("BID_TRACE"))
                    printf("bid phase=%d eps=%.4g demand=%d offers=%lld\n",phases,eps,demand,bids-old);
                if(limited||eps<=1.e-13)break;
            }
            seed(2e-12);
            for(int i:queue){
                double a0=inf;
                for(int k=ap[i];k<ap[i+1];k++)a0=min(a0,cost[k]-v[ai[k]]);
                u[i]=a0;
            }
            printf("auction initial=%d remaining=%zu phases=%d bids=%lld reads=%lld heaps=%zu updates=%lld ceiling=%d elapsed_ms=%.6f\n",
                initial,queue.size(),phases,bids,visits,pools.size(),repairs,int(limited),now()-before);
            if(queue.size()>size_t(initial)){
                u.swap(oldU);v.swap(oldV);match.swap(oldMatch);owner.swap(oldOwner);
                printf("auction_reset unassigned=%zu\n",queue.size());
            }
            audit=true;
        }

        for(int r:perm)if(match[r]<0){
            searches++;
            heap.clear();settled.clear();touched.clear();
            double shortest=inf;int target=-1;
            auto relax=[&](int i,double d){
                for(int k=ap[i];k<ap[i+1];k++){
                    int j=ai[k];if(done[j]||cost[k]>=inf)continue;
                    scans++;
                    double nd=d+max(0.,(cost[k]-u[i])-v[j]);
                    if(nd>=dist[j]||nd>=shortest)continue;
                    if(dist[j]>=inf)touched.push_back(j);
                    pred[j]=i;dist[j]=nd;
                    if(owner[j]<0){target=j;shortest=nd;}
                    else{heap.emplace_back(nd,j);push_heap(heap.begin(),heap.end(),greater<Candidate>());}
                }
            };
            relax(r,0.);
            while(!heap.empty()&&heap.front().first<shortest){
                pop_heap(heap.begin(),heap.end(),greater<Candidate>());
                auto [d,j]=heap.back();heap.pop_back();
                if(done[j]||d>dist[j])continue;
                done[j]=1;settled.push_back(j);relax(owner[j],d);
            }
            if(target<0)return false;
            u[r]+=shortest;
            for(int j:settled){
                double delta=shortest-dist[j];
                u[owner[j]]+=delta;v[j]-=delta;done[j]=0;
            }
            for(int j=target;j>=0;){
                int i=pred[j],z=match[i];
                match[i]=j;owner[j]=i;j=z;changes++;
            }
            for(int j:touched)dist[j]=inf;
        }
        double tight=0.,viol=0.,objective=0.;
        if(audit){
            for(int i=0;i<n;i++){
                bool found=false;
                for(int k=ap[i];k<ap[i+1];k++){
                    int j=ai[k];
                    double reduced=(cost[k]-u[i])-v[j];
                    viol=max(viol,-reduced);
                    if(match[i]==j){
                        if(owner[j]!=i||cost[k]>=inf)return false;
                        found=true;tight=max(tight,abs(reduced));objective+=cost[k];
                    }
                }
                if(!found)return false;
            }
            printf("certificate neglog=%.13g tight=%.5g violation=%.5g\n",objective,tight,viol);
            if(tight>1.e-9||viol>1.e-9)return false;
        }
        printf("matching roots=%d paths=%d scans=%lld\n",searches,changes,scans);
        return true;
    }
};
