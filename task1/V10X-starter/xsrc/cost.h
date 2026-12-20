#pragma once
// Estimate cost on the directed Schur graph left after independent rounds.
// Diagonals are implicit. Predict dependencies *after* the same grouping as
// the numeric solver. No original coefficients, GPU times or target names
// are used to rank the residual alternatives.
struct ResidualCost {
    int depth=0,scalarDepth=0,nnz=0;
    long long work=0;
    double estimate=1.e99;
    bool compute(const vector<int>&r,const vector<int>&c,const vector<int>&p,int tail,int thr){
        const int n=int(p.size());
        vector<int> inv(n),mark(n,-1),cut(n),up(n+1),lp(n+1),l,u,deg(n),couple(n),scalar(n);
        for(int i=0;i<n;i++)inv[p[i]]=i;
        l.reserve(c.size()*3);u.reserve(c.size()*3);
        long long visits=0;
        for(int i=0;i<n;i++){
            auto add=[&](int a){
                if(i!=a&&mark[a]!=i){
                    mark[a]=i;
                    if(a<i)l.push_back(a);else u.push_back(a);
                }
            };
            for(int j=r[p[i]];j<r[p[i]+1];j++)add(inv[c[j]]);
            int lev=scalar[i];
            for(int j=lp[i];j<int(l.size());j++){
                int k=l[j],begin=up[k],end=cut[k];bool pair=false;
                work+=up[k+1]-begin;visits+=end-begin;
                lev=max(lev,scalar[k]+1);deg[k]++;couple[k]|=(k+1==i);
                for(int t=begin;t<end;t++){
                    int a=u[t];pair|=a==i;add(a);
                }
                if(pair){
                    int t=begin;
                    for(int h=begin;h<end;h++)if(u[h]<=i){swap(u[t],u[h]);t++;}
                    cut[k]=t;
                }
            }
            if(l.size()+u.size()>9000000||visits>90000000)return false;
            scalar[i]=lev;scalarDepth=max(scalarDepth,lev+1);
            lp[i+1]=l.size();cut[i]=up[i+1]=u.size();
            deg[i]+=up[i+1]-up[i];
            for(int j=up[i];j<up[i+1];j++){
                int a=u[j];couple[i]|=a==i+1;scalar[a]=max(scalar[a],lev+1);
            }
        }
        nnz=int(n+u.size()+l.size());
        vector<int> id(n),b,level(n);
        for(int i=0;i<n;){
            int size=1;bool force=i>=n-tail;
            if(force)size=min(16,n-i);
            else if(deg[i]>=thr){
                for(;size<16&&i+size<n;size++)if(deg[i+size]<thr/2||!couple[i+size-1])break;
                if(size<3)size=1;
            }
            fill(id.begin()+i,id.begin()+i+size,b.size());
            b.push_back(i);i+=size;
        }
        b.push_back(n);
        for(int h=0;h+1<int(b.size());h++){
            int start=b[h],end=b[h+1];
            for(int k=lp[start];k<lp[end];k++){
                int a=id[l[k]];if(a!=h)level[h]=max(level[h],level[a]+1);
            }
            for(int k=up[start];k<up[end];k++){
                int a=id[u[k]];if(a!=h)level[a]=max(level[a],level[h]+1);
            }
            depth=max(depth,level[h]+1);
        }
        // Comparative cost, in microsecond-scale units. Approximate latency
        // per dependent level, outer product work and per-slot traffic.
        estimate=16.*depth+work/1300000.+nnz/25000.;
        return true;
    }
};
struct OrderCandidate {
    int id=0;
    ResidualCost cost;
    vector<int> permutation;
    static uint32_t hash(uint32_t a){
        a^=a>>16;a*=0x7feb352du;a^=a>>15;a*=0x846ca68bu;a^=a>>16;return a;
    }
    void run(const vector<int>&r,const vector<int>&c,int candidate,int tail,int thr){
        id=candidate;
        int n=int(r.size()-1);
        // Same graph. Change tie resolution by vertex reindexing. AMD's
        // control vector is per candidate and can be used concurrently.
        vector<int> a(n),inv(n),ptr(n+1),col(c.size()),o(n);
        iota(a.begin(),a.end(),0);
        int method=candidate;
        if(method==1)reverse(a.begin(),a.end());
        else if(method>=2&&method<=5){
            vector<int> in(n),priority(n);
            for(int x:c)in[x]++;
            for(int i=0;i<n;i++){
                int out=r[i+1]-r[i];
                priority[i]=method==2?out+in[i]:method==3?min(out,in[i]):method==4?in[i]-out:-(out+in[i]);
            }
            stable_sort(a.begin(),a.end(),[&](int x,int y){return priority[x]<priority[y];});
        }else if(method>9){
            uint32_t state=hash(method+1);
            for(int i=n-1;i>0;i--){state=hash(state+uint32_t(i));swap(a[i],a[state%uint32_t(i+1)]);}
        }
        for(int i=0;i<n;i++)inv[a[i]]=i;
        for(int i=0;i<n;i++){
            int t=ptr[i];
            for(int j=r[a[i]];j<r[a[i]+1];j++)col[t++]=inv[c[j]];
            ptr[i+1]=t;sort(col.begin()+ptr[i],col.begin()+t);
        }
        double ctl[5]={10.,1.,0.,0.,0.};
        if(method==6)ctl[1]=0.;
        if(method==7)ctl[0]=2.;
        if(method==8)ctl[0]=4.;
        if(method==9)ctl[0]=0.;
        if(amd_order(n,ptr.data(),col.data(),o.data(),ctl,nullptr)<0)return;
        permutation.resize(n);
        for(int i=0;i<n;i++)permutation[i]=a[o[i]];
        cost.compute(r,c,permutation,tail,thr);
    }
    static void select(const vector<int>&r,const vector<int>&c,vector<int>&out,int count,int forced,int tail,int thr,bool safe){
        double start=now();
        if(safe)count=3;
        const int shortlist[3]={0,5,6};
        vector<OrderCandidate> all(count);
        #pragma omp parallel for schedule(dynamic,1)
        for(int i=0;i<count;i++)all[i].run(r,c,safe?shortlist[i]:forced<0?i:forced,tail,thr);
        int best=0;
        for(int i=0;i<count;i++){
            auto &v=all[i];auto &w=v.cost;
            bool dominated=safe&&all[0].cost.estimate<1.e98&&
                (w.nnz>all[0].cost.nnz||w.work>all[0].cost.work);
            if(!dominated&&w.estimate<all[best].cost.estimate)best=i;
            printf("candidate id=%d depth=%d scalar=%d nnz=%d work=%lld estimate=%.6f\n",v.id,w.depth,w.scalarDepth,w.nnz,w.work,w.estimate);
        }
        require(all[best].permutation.size()==out.size(),"residual permutation");
        out.swap(all[best].permutation);
        printf("selection candidate=%d alternatives=%d protected=%d cost_ms=%.6f\n",all[best].id,count,int(safe),now()-start);
    }
};
