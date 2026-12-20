#pragma once
// Build a row and column permutation, never a reduced RHS or a GPU shortcut.
// Recognize an equality forest and small local systems. Estimate the interface
// only to select pivots and obtain an ordering. The regular directed symbolic
// factorization and all production GPU replays still see the full matrix.
struct NetworkOrder {
    using Cell=pair<int,double>;
    using Row=vector<Cell>;
    struct DSU {
        vector<int> rep;
        DSU(int n):rep(n,-1){}
        int find(int x){int r=x;while(rep[r]>=0)r=rep[r];
            while(x!=r){int k=rep[x];rep[x]=r;x=k;}return r;}
        bool link(int x,int y){
            x=find(x);y=find(y);if(x==y)return false;
            if(rep[x]>rep[y])swap(x,y);
            rep[x]+=rep[y];rep[y]=x;return true;
        }
    };
    vector<int> p,q;
    int constraints=0,local=0,flows=0,width=0,numLocal=0;
    long long terms=0;
    bool head(int n,const int*ap,const int*ai,const double*a){
        DSU sets(n);
        vector<vector<pair<int,int>>> field(n);
        vector<unsigned char> eq(n);
        for(int i=0;i<n;i++)if(ap[i+1]-ap[i]==2&&a[ap[i]]!=0.&&a[ap[i]]==-a[ap[i]+1]){
            int u=ai[ap[i]],v=ai[ap[i]+1];
            if(!sets.link(u,v))return false;
            field[u].emplace_back(v,i);field[v].emplace_back(u,i);eq[i]=1;constraints++;
        }
        if(constraints*5<n)return false;
        vector<int> queue,seen(n);
        for(int root=0;root<n;root++)if(!seen[root]&&!field[root].empty()){
            queue.clear();queue.push_back(root);seen[root]=1;
            for(size_t h=0;h<queue.size();h++){
                for(auto [v,i]:field[queue[h]])if(!seen[v]){
                    seen[v]=1;queue.push_back(v);p.push_back(i);q.push_back(v);
                }
                if(queue.size()>128)return false;
            }
        }
        if(int(q.size())!=constraints)return false;
        // Variables not constrained by the forest can be eliminated in
        // independent blocks meeting only at the flux-balance equations.
        vector<int> first(n,-1);
        for(int i=0;i<n;i++)if(!eq[i]){
            bool balance=ap[i+1]-ap[i]>2;
            for(int k=ap[i];k<ap[i+1];k++)balance&=(fabs(a[k])==1.);
            if(balance)continue;
            for(int k=ap[i];k<ap[i+1];k++)if(field[ai[k]].empty()){
                int u=ai[k];
                if(first[i]<0)first[i]=u;else sets.link(first[i],u);
            }
            if(first[i]<0)return false;
        }
        vector<vector<int>> rows(n),cols(n);
        for(int i=0;i<n;i++){
            if(field[i].empty())cols[sets.find(i)].push_back(i);
            if(first[i]>=0)rows[sets.find(first[i])].push_back(i);
        }
        vector<int> ix(n,-1);
        for(int t=0;t<n;t++)if(!cols[t].empty()){
            auto &r=rows[t],&c=cols[t];
            int m=r.size(),w=c.size();
            if(!m||max(m,w)>12||abs(m-w)>1)return false;
            width=max(width,max(m,w));numLocal++;
            // Complete pivoting within each local constitutive block. A
            // surplus row/column is deliberately deferred to the interface.
            double b[12][12]={};
            for(int j=0;j<w;j++)ix[c[j]]=j;
            for(int i=0;i<m;i++)for(int k=ap[r[i]];k<ap[r[i]+1];k++){
                int j=ix[ai[k]];if(j>=0)b[i][j]=a[k];
            }
            for(int j:c)ix[j]=-1;
            for(int h=0;h<min(m,w);h++){
                int I=h,J=h;
                for(int i=h;i<m;i++)for(int j=h;j<w;j++)
                    if(fabs(b[i][j])>fabs(b[I][J])){I=i;J=j;}
                if(!isfinite(b[I][J])||fabs(b[I][J])<1.e-28)return false;
                swap(r[h],r[I]);swap(c[h],c[J]);
                for(int j=h;j<w;j++)swap(b[h][j],b[I][j]);
                for(int i=h;i<m;i++)swap(b[i][h],b[i][J]);
                p.push_back(r[h]);q.push_back(c[h]);local++;
                for(int i=h+1;i<m;i++){
                    double v=b[i][h]/b[h][h];
                    for(int j=h+1;j<w;j++)b[i][j]-=v*b[h][j];
                }
            }
        }
        return p.size()*4>=size_t(n)*3&&p.size()<size_t(n);
    }
    bool schur(int n,const int*ap,const int*ai,const double*a,vector<int>&r,vector<int>&c,vector<Row>&B){
        int used=q.size();
        vector<int> ind(n,n),usedRow(n),col(n,-1);
        for(int i=0;i<used;i++){ind[q[i]]=i;usedRow[p[i]]=1;}
        for(int i=0;i<n;i++){
            if(!usedRow[i])r.push_back(i);
            if(ind[i]==n){col[i]=c.size();c.push_back(i);}
        }
        if(r.size()!=c.size()||r.size()+q.size()!=size_t(n))return false;
        B.resize(r.size());
        vector<Row> U(used);vector<double> tmp(n);
        vector<int> mark(n,-1),live,heap;
        for(int t=0;t<n;t++){
            int i=t<used?p[t]:r[t-used];
            int front=min(t,used);
            live.clear();heap.clear();
            auto put=[&](int j,double x){
                if(mark[j]!=t){
                    mark[j]=t;tmp[j]=x;
                    if(ind[j]<front){heap.push_back(ind[j]);push_heap(heap.begin(),heap.end(),greater<int>());}
                    else live.push_back(j);
                }else tmp[j]+=x;
            };
            for(int k=ap[i];k<ap[i+1];k++)put(ai[k],a[k]);
            while(!heap.empty()){
                pop_heap(heap.begin(),heap.end(),greater<int>());
                int k=heap.back();heap.pop_back();
                double factor=tmp[q[k]];
                terms+=U[k].size();
                if(terms>150000000LL||live.size()>128)return false;
                for(auto [j,x]:U[k])put(j,-factor*x);
            }
            if(t<used){
                if(mark[q[t]]!=t||!isfinite(tmp[q[t]])||fabs(tmp[q[t]])<1.e-28)return false;
                for(int j:live)if(j!=q[t])U[t].emplace_back(j,tmp[j]/tmp[q[t]]);
            }else{
                for(int j:live)if(tmp[j]!=0.)B[t-used].emplace_back(col[j],tmp[j]);
            }
        }
        return true;
    }
    bool last(vector<Row>&B,vector<int>&r,vector<int>&c){
        int m=r.size();
        vector<int> count(m),pr(m,-1),chosen(m,-1),active(m,-1),idx(m,-1);
        vector<double> maxv(m);
        for(int i=0;i<m;i++)for(auto [j,v]:B[i]){
            if(j<0||j>=m||!isfinite(v))return false;
            count[j]++;
            if(abs(v)>abs(maxv[j])){maxv[j]=v;pr[j]=i;}
        }
        for(int i=0;i<m;i++){
            int cnt=0;
            for(auto [j,v]:B[i])if(count[j]==2)cnt++;
            if(cnt>1)return false;
        }
        for(int j=0;j<m;j++)if(count[j]==2){
            int i=pr[j];
            if(i<0||chosen[i]>=0||!maxv[j])return false;
            p.push_back(r[i]);q.push_back(c[j]);
            chosen[i]=j;flows++;
        }
        vector<int> ord,cols;
        for(int i=0;i<m;i++){
            if(chosen[i]<0)ord.push_back(i);
            if(count[i]!=2){idx[i]=cols.size();cols.push_back(i);}
        }
        int h=ord.size();
        if(!h||int(cols.size())!=h)return false;
        vector<Row> A(h);
        vector<int> mark(m,-1),list;
        vector<double> tmp(m);
        for(int k=0;k<h;k++){
            int i=ord[k];list.clear();
            auto put=[&](int j,double v){
                if(mark[j]!=k){mark[j]=k;tmp[j]=0;list.push_back(j);}
                tmp[j]+=v;
            };
            for(auto [j,v]:B[i]){
                if(count[j]!=2)put(j,v);
                else{
                    double w=-v/maxv[j];
                    for(auto [l,x]:B[pr[j]])if(l!=j)put(l,w*x);
                }
            }
            for(int j:list)if(tmp[j]!=0.){
                if(idx[j]<0||!isfinite(tmp[j]))return false;
                A[k].emplace_back(idx[j],tmp[j]);
            }
            if(A[k].empty())return false;
        }
        vector<int> perm(h),mate(h,-1),owner(h,-1),keep,drop,unused;
        iota(perm.begin(),perm.end(),0);
        stable_sort(perm.begin(),perm.end(),[&](int x,int y){return A[x].size()<A[y].size();});
        for(int i:perm){
            int best=-1;double mx=0.;
            for(auto [j,v]:A[i])if(abs(v)>mx){mx=abs(v);best=j;}
            if(best<0||owner[best]>=0)continue;
            owner[best]=i;mate[i]=best;
        }
        for(int i=0;i<h;i++){
            if(mate[i]<0)drop.push_back(i);else keep.push_back(i);
            if(owner[i]<0)unused.push_back(i);
        }
        if(drop.size()!=unused.size()||drop.size()>max(size_t(16),size_t(h/200)))return false;
        // Avoid breaking a long sequence of strong edges merely to accommodate
        // a single global voltage constraint. Place that border last.
        vector<int> pos(h,-1),rp(1,0),ci,o(keep.size());
        for(int k=0;k<int(keep.size());k++)pos[mate[keep[k]]]=k;
        for(int k=0;k<int(keep.size());k++){
            for(auto [j,v]:A[keep[k]])if(pos[j]>=0&&pos[j]!=k)ci.push_back(pos[j]);
            sort(ci.begin()+rp.back(),ci.end());rp.push_back(ci.size());
        }
        if(tune("NETWORK_AMD",0))DirectedOrdering::amdOrder(rp,ci,o);
        else DirectedOrdering::metisOrder(rp,ci,o);
        for(int k:o){int i=keep[k];p.push_back(r[ord[i]]);q.push_back(c[cols[mate[i]]]);}
        for(int k=0;k<int(drop.size());k++){p.push_back(r[ord[drop[k]]]);q.push_back(c[cols[unused[k]]]);}
        printf("network equalities=%d local=%d groups=%d width=%d flows=%d interface=%d border=%zu terms=%lld\n",
              constraints,local,numLocal,width,flows,h,drop.size(),terms);
        return true;
    }
    bool propose(int n,const int*ap,const int*ai,const double*a,vector<int>&rp,vector<int>&cp){
        double t=now();
        if(!head(n,ap,ai,a))return false;
        vector<Row> B;vector<int> r,c;
        if(!schur(n,ap,ai,a,r,c,B)||!last(B,r,c))return false;
        vector<unsigned char> checkR(n),checkC(n);
        if(p.size()!=size_t(n)||q.size()!=p.size())return false;
        for(int i=0;i<n;i++)if(p[i]<0||q[i]<0||p[i]>=n||q[i]>=n||checkR[p[i]]++||checkC[q[i]]++)return false;
        rp.swap(p);cp.swap(q);
        printf("network_plan ms=%.6f\n",now()-t);
        return true;
    }
};
