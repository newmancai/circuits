#pragma once
// Work with the actual directed fill graph. Pivots earlier than a chosen
// frontier belong to one component whenever either L or U links them.
struct Parts {
    int cut=0,cards=0;
    vector<int> node,owner;
    vector<long long> load;
    vector<long long> cost;
    struct Sets {
        vector<int> p;
        vector<long long> wt;
        long long peak=0;
        explicit Sets(int n):p(n,-1),wt(n,0){}
        int find(int k){return p[k]<0?k:(p[k]=find(p[k]));}
        void join(int a,int b){
            a=find(a);b=find(b);if(a==b)return;
            if(p[a]>p[b])swap(a,b);
            p[a]+=p[b];p[b]=a;wt[a]+=wt[b];peak=max(peak,wt[a]);
        }
    };
    template<class F>void links(const Plan&p,int h,F fn)const{
        auto &z=p.nodes[h];
        for(int j=0;j<z.m;j++)fn(node[p.rows[z.ri+j]]);
        for(int j=0;j<z.w-1;j++)fn(node[p.cols[z.ci+j]]);
    }
    void build(const Plan&p,int ng,int maxcut){
        int count=p.nodes.size();cards=ng;
        node.assign(p.n,-1);cost.resize(count);
        for(int h=0;h<count;h++){
            auto z=p.nodes[h];
            for(int j=0;j<z.s;j++)node[z.start+j]=h;
            long long n=z.s==1?(1LL*z.m*z.w>512?(1LL*z.m*z.w+255)/256:0):1LL*((z.m+15)/16)*((z.w+15)/16);
            cost[h]=n+(z.s==1?1:5*((max(z.m,z.w)+15)/16));
        }
        int chosen=tune("CUT_LEVEL",0);
        maxcut=min(maxcut,int(p.batches.size())-1);
        require(maxcut>0&&chosen>=0&&chosen<=maxcut,"cut exceeds uncompressed range");
        vector<vector<int>> incoming(count);
        for(int k=0;k<maxcut;k++){
            auto b=p.batches[k];
            for(int j=b.begin;j<b.finish;j++){
                int h=p.order[j];
                links(p,h,[&](int u){
                    require(p.nodes[u].level>k,"noncausal ordering");
                    if(p.nodes[u].level<maxcut)incoming[u].push_back(h);
                });
            }
        }
        Sets d(count);long long total=0,best=-1;
        for(int k=0;k<maxcut;k++){
            auto b=p.batches[k];
            for(int j=b.begin;j<b.finish;j++){
                int h=p.order[j];
                total+=cost[h];d.wt[h]=cost[h];d.peak=max(d.peak,cost[h]);
                for(int u:incoming[h])d.join(u,h);
            }
            long long save=total-max(d.peak,(total+ng-1)/ng);
            if(save>best){best=save;cut=k+1;}
            if(getenv("LIST_CUTS"))printf("possible cut=%d prefix=%lld peak=%lld save=%lld\n",k+1,total,d.peak,save);
        }
        if(chosen)cut=chosen;
        d=Sets(count);
        for(int h=0;h<count;h++)if(p.nodes[h].level<cut)d.wt[h]=cost[h];
        for(int h=0;h<count;h++)if(p.nodes[h].level<cut)for(int u:incoming[h])d.join(u,h);
        vector<pair<long long,int>> roots;
        for(int h=0;h<count;h++)if(d.p[h]<0&&d.wt[h])roots.push_back({-d.wt[h],h});
        sort(roots.begin(),roots.end());
        owner.assign(count,0);load.assign(ng,0);
        for(auto item:roots){
            int id=int(min_element(load.begin(),load.end())-load.begin());
            owner[item.second]=id;load[id]-=item.first;
        }
        for(int h=0;h<count;h++)if(p.nodes[h].level<cut)owner[h]=owner[d.find(h)];
        for(int h=0;h<count;h++)if(p.nodes[h].level<cut)links(p,h,[&](int u){
            require(p.nodes[u].level>=cut||owner[h]==owner[u],"edge crosses prefix");
        });
        printf("partition cards=%d depth=%zu cut=%d components=%zu total_cost=%lld",ng,p.batches.size(),cut,roots.size(),accumulate(cost.begin(),cost.end(),0LL));
        for(int id=0;id<ng;id++)printf(" w%d=%lld",id,load[id]);puts("");
    }
    // Row r gets a Schur contribution from worker id only if it occurs
    // below one of its pivots. Include the suffix columns of such rows,
    // including any zero-contribution entries, to avoid a dense mask.
    void boundary(const Plan&p,int id,vector<int>&dst,vector<int>&solution)const{
        vector<char> rows(p.n);
        for(int h=0;h<int(owner.size());h++)if(owner[h]==id){
            auto z=p.nodes[h];
            for(int j=0;j<z.s;j++)solution.push_back(p.q[z.start+j]);
            for(int j=0;j<z.m;j++)rows[p.rows[z.ri+j]]=1;
        }
        for(int i=0;i<p.n;i++)if(rows[i]&&p.nodes[node[i]].level>=cut){
            for(int j=p.rp[i];j<p.rp[i+1];j++)if(p.nodes[node[p.col[j]]].level>=cut)dst.push_back(j);
            dst.push_back(p.nz+i);
        }
        sort(solution.begin(),solution.end());
    }
};
