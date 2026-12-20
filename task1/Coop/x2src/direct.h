#pragma once
// Static pivot symbolic LU. L is stored as sorted rows including its diagonal,
// U as sorted strict upper rows. The original structural zeros are retained.
struct DirectPattern{
    vector<size_t> lp,up;
    vector<int> l,u,p,q;
    long long visits=0,work=0;
    int steps=0;
    bool build(int n,const int* ap,const int* ai,int budget=44000000){
        vector<int> inv(n),mark(n,-1),prune(n),levels(n),front;
        for(int i=0;i<n;i++)inv[q[i]]=i;
        up.resize(n+1);lp.resize(n+1);
        l.reserve(size_t(ap[n])*2);u.reserve(size_t(ap[n])*2);
        front.reserve(n);
        long long cap=3000000000LL;
        for(int i=0;i<n;i++){
            front.clear();
            bool diag=false;
            auto add=[&](int j){
                if(j==i){diag=true;return;}
                if(mark[j]!=i){
                    mark[j]=i;
                    if(j<i)front.push_back(j);
                    else u.push_back(j);
                }
            };
            for(int z=ap[p[i]];z<ap[p[i]+1];z++){
                int k=inv[ai[z]];diag|=k==i;add(k);
            }
            for(size_t h=0;h<front.size();++h){
                int k=front[h];
                int start=up[k],end=prune[k];
                visits+=end-start;
                bool pair=false;
                for(int z=start;z<end;z++){
                    int j=u[z];pair|=(j==i);add(j);
                }
                if(pair){
                    // If k -> i and row i reaches k, all j>i reached via k
                    // are also reached via i. Retain the edge k -> i itself.
                    auto stop=partition(u.begin()+start,u.begin()+end,[&](int x){return x<=i;});
                    prune[k]=stop-u.begin();
                }
            }
            if(!diag)return false;
            l.insert(l.end(),front.begin(),front.end());l.push_back(i);
            lp[i+1]=l.size();up[i+1]=prune[i]=u.size();
            if(l.size()+u.size()>size_t(budget)||visits>cap)return false;
        }
        #pragma omp parallel for schedule(dynamic,512)
        for(int i=0;i<n;i++){
            sort(l.begin()+lp[i],l.begin()+lp[i+1]-1);
            sort(u.begin()+up[i],u.begin()+up[i+1]);
        }
        for(int i=0;i<n;i++){
            int level=levels[i];
            for(size_t j=lp[i];j<lp[i+1]-1;j++){
                int k=l[j];
                level=max(level,levels[k]+1);
                work+=up[k+1]-up[k];
            }
            levels[i]=level;
            steps=max(steps,level+1);
            for(size_t k=up[i];k<up[i+1];k++)levels[u[k]]=max(levels[u[k]],level+1);
        }
        printf("symbolic visits=%lld nnz=%zu work=%lld scalar_levels=%d\n",visits,l.size()+u.size(),work,steps);
        return true;
    }
};
