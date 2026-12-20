#pragma once
// Relabeling by a topological order of the exact (L + U^T) DAG.
// Commuting independent pivots changes neither scalar fill nor useful work.
// Prefer newly-ready successors on a longest downstream path so that they
// become consecutive pivots eligible for a register block.
static vector<int> paths(const HybridPattern&d,int threshold,int mode){
    const int n=int(d.p.size());
    vector<int> ptr(n+1),remain(n),height(n,1),out;out.reserve(n);
    for(int i=0;i<n;i++){
        int m=int(d.lp[i+1]-d.lp[i])-1;
        remain[i]+=m;ptr[i+1]+=int(d.up[i+1]-d.up[i]);
        for(int j=0;j<m;j++)ptr[d.l[d.lp[i]+j]+1]++;
        for(size_t j=d.up[i];j<d.up[i+1];j++)remain[d.u[j]]++;
    }
    partial_sum(ptr.begin(),ptr.end(),ptr.begin());
    auto cur=ptr;
    vector<int> adj(ptr[n]);
    for(int i=0;i<n;i++){
        for(size_t j=d.up[i];j<d.up[i+1];j++)adj[cur[i]++]=d.u[j];
        for(size_t j=d.lp[i];j+1<d.lp[i+1];j++){
            int k=d.l[j];adj[cur[k]++]=i;
        }
    }
    for(int i=n-1;i>=0;i--)for(int j=ptr[i];j<ptr[i+1];j++)height[i]=max(height[i],height[adj[j]]+1);
    for(int root=0;root<n;root++){
        if(remain[root]<0)continue;
        int at=root;
        require(remain[root]==0,"DAG order");
        while(at>=0){
            out.push_back(at);remain[at]=-1;
            int next=-1,deg=ptr[at+1]-ptr[at];
            long long best=LLONG_MIN;
            for(int j=ptr[at];j<ptr[at+1];j++){
                int k=adj[j];
                if(--remain[k]!=0)continue;
                int wt=ptr[k+1]-ptr[k];
                if(wt<threshold/2||deg<threshold/2)continue;
                if(mode>=2&&(wt>4*deg+16||deg>4*wt+16))continue;
                long long key=1LL*height[k]*int64_t(n+1)*8-abs(wt-deg);
                if(key>best){next=k;best=key;}
            }
            at=next;
        }
    }
    require(int(out.size())==n,"DAG coverage");
    return out;
}
static HybridPattern relocate(const HybridPattern &d,const vector<int> &v){
    int n=v.size();
    HybridPattern z;
    vector<int> rank(n);
    z.p.resize(n);z.q.resize(n);z.lp.resize(n+1);z.up.resize(n+1);
    z.work=d.work;z.steps=d.steps;z.visits=d.visits;
    z.swapped=d.swapped;z.prefix=d.prefix;z.tested=d.tested;
    z.l.reserve(d.l.size());z.u.reserve(d.u.size());
    for(int i=0;i<n;i++)rank[v[i]]=i;
    for(int i=0;i<n;i++){
        int old=v[i];
        z.p[i]=d.p[old];z.q[i]=d.q[old];
        for(size_t j=d.lp[old];j<d.lp[old+1];j++){
            int a=rank[d.l[j]];require(a<=i,"contraction L");z.l.push_back(a);
        }
        for(size_t j=d.up[old];j<d.up[old+1];j++){
            int a=rank[d.u[j]];require(a>i,"contraction U");z.u.push_back(a);
        }
        z.lp[i+1]=z.l.size();z.up[i+1]=z.u.size();
    }
    #pragma omp parallel for schedule(dynamic,256)
    for(int i=0;i<n;i++){
        sort(z.l.begin()+z.lp[i],z.l.begin()+z.lp[i+1]);
        sort(z.u.begin()+z.up[i],z.u.begin()+z.up[i+1]);
    }
    return z;
}
