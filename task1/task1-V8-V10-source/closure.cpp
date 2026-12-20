// Independent diagnostic for a fixed row/column order. Count exact fill
// after symmetrizing the ordered pattern (diagonals included once). No
// access to a library's elimination tree and no explicit dense factor.
#include <cstdio>
#include <algorithm>
#include <vector>
#include <cstring>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <random>
using namespace std;
struct Entry{int i,j;double a;};
static void require(bool b,const char *s){if(!b){fprintf(stderr,"FAIL %s\n",s);exit(2);}}
using Lower=vector<vector<int>>;
static long long slots(Lower &lower,bool report){
    int n=lower.size(),maxd=0;
    vector<int> parent(n+1,n),ancestor(n,-1),depth(n+1),ord(n+1);
    long long edges=0;
    for(int i=0;i<n;i++)for(int k:lower[i]){
        while(k!=-1&&k<i){
            int r=ancestor[k];ancestor[k]=i;
            if(r==-1)parent[k]=i;
            k=r;
        }
    }
    vector<int> next(n,-1),first(n+1,-1);
    for(int i=n-1;i>=0;--i){
        next[i]=first[parent[i]];first[parent[i]]=i;
        depth[i]=depth[parent[i]]+1;maxd=max(maxd,depth[i]);
    }
    vector<int> stack={n};int timer=0;
    while(!stack.empty()){
        int x=stack.back();stack.pop_back();ord[x]=timer++;
        for(int k=first[x];k>=0;k=next[k])stack.push_back(k);
    }
    vector<vector<int>> up={parent};
    for(int p=1;(1<<p)<=maxd;p++){
        vector<int> v(n+1);
        auto &last=up.back();
        for(int i=0;i<=n;i++)v[i]=last[last[i]];
        up.push_back(move(v));
    }
    auto lca=[&](int a,int b){
        if(depth[a]<depth[b])swap(a,b);
        int dif=depth[a]-depth[b];
        for(int p=0;dif;p++,dif>>=1)if(dif&1)a=up[p][a];
        if(a==b)return a;
        for(int p=int(up.size())-1;p>=0;--p)if(up[p][a]!=up[p][b]){
            a=up[p][a];b=up[p][b];
        }
        return parent[a];
    };
    int largest=0;long long off=0;
    for(int i=0;i<n;++i){
        auto &a=lower[i];
        sort(a.begin(),a.end(),[&](int x,int y){return ord[x]<ord[y];});
        a.erase(unique(a.begin(),a.end()),a.end());edges+=a.size();
        // New vertices on each rootward path end at the LCA with
        // the previous start in preorder. The diagonal is not repeated.
        int prev=i,count=0;
        for(int x:a){
            count+=depth[x]-depth[lca(x,prev)];prev=x;
        }
        require(count<=i,"path count");largest=max(largest,count);
        off+=count;
    }
    if(report)printf("closure n=%d input=%lld levels=%d max_lower=%d triangular=%lld symmetric=%lld\n",
      n,n+2*edges,maxd,largest,n+off,n+2*off);
    return n+2*off;
}
static void validate(){
    mt19937 rng(714726);
    for(int test=0;test<1024;test++){
        int n=1+rng()%72,d=rng()%50;
        Lower a(n);vector<vector<int>> hit(n,vector<int>(n));
        for(int i=0;i<n;i++)for(int j=0;j<i;j++)if(int(rng()%100)<d){
            a[i].push_back(j);hit[i][j]=1;if(rng()%3==0)a[i].push_back(j);
        }
        long long nnz=n;
        for(int k=0;k<n;k++)for(int i=k+1;i<n;i++)if(hit[i][k]){
            nnz+=2;
            for(int j=k+1;j<i;j++)hit[i][j]|=hit[j][k];
        }
        require(slots(a,false)==nnz,"closure selftest");
    }
    puts("PASS 1024 closure tests");
}
int main(int argc,char**argv){
    if(argc==2&&!strcmp(argv[1],"--selftest")){validate();return 0;}
    require(argc>=3,"closure matrix.mtx perm.bin [perm.bin ...]");
    const char *file=argv[1],*mode="closure",*order="file";
    #include "input.inc"
    for(int a=2;a<argc;a++){
        vector<int> p(n),q(n),used(n),iq(n,-1);
        FILE *f=fopen(argv[a],"rb");require(f,"permutation");
        require(fread(p.data(),4,n,f)==size_t(n)&&fread(q.data(),4,n,f)==size_t(n)&&fgetc(f)==EOF,"file length");fclose(f);
        for(int i=0;i<n;i++){
            require(p[i]>=0&&p[i]<n&&q[i]>=0&&q[i]<n&&!used[p[i]]&&iq[q[i]]<0,"permutation");
            used[p[i]]=1;iq[q[i]]=i;
        }
        Lower lower(n);
        for(int i=0;i<n;i++)for(int k=r[p[i]];k<r[p[i]+1];k++){
            int t=iq[j[k]];
            if(i!=t)lower[max(i,t)].push_back(min(i,t));
        }
        printf("perm=%s ",argv[a]);slots(lower,true);
    }
}
