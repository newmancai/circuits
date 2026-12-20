// This test needs no CUDA, CKTSO, AMD, or METIS.
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cmath>
#include <climits>
#include <vector>
#include <numeric>
#include <cstring>
#include <random>
#include <algorithm>
using namespace std;
static void require(bool flag,const char* text){if(!flag){fprintf(stderr,"FAIL %s\n",text);exit(1);}}
#define FRONT_ONLY
#include "planner.h"
#include "pivot.h"
#include "prediction.h"
#include "contract.h"
static long long oracle(int n,const vector<int>&ap,const vector<int>&aj,const HybridPattern &d){
    vector<int> inv(n);
    for(int i=0;i<n;i++)inv[d.q[i]]=i;
    vector<vector<int>> M(n,vector<int>(n));
    for(int i=0;i<n;i++)for(int t=ap[d.p[i]];t<ap[d.p[i]+1];t++)M[i][inv[aj[t]]]=1;
    long long ops=0;
    for(int k=0;k<n;k++)for(int i=k+1;i<n;i++)if(M[i][k])
        for(int j=k+1;j<n;j++)if(M[k][j]){M[i][j]=1;ops++;}
    for(int i=0;i<n;i++){
        size_t a=d.lp[i],b=d.up[i];
        for(int j=0;j<n;j++)if(M[i][j]){
            if(j<=i)require(a<d.lp[i+1]&&d.l[a++]==j,"oracle lower");
            else require(b<d.up[i+1]&&d.u[b++]==j,"oracle upper");
        }
        require(a==d.lp[i+1]&&b==d.up[i+1],"extra fill");
    }
    return ops;
}
int main(){
    mt19937 rng(120765);int changed=0;
    for(int t=0;t<1024;t++){
        int n=1+rng()%128;
        vector<int> ptr(1),col,q(n),p(n);
        iota(q.begin(),q.end(),0);iota(p.begin(),p.end(),0);
        shuffle(q.begin(),q.end(),rng);
        vector<double> a;
        for(int i=0;i<n;i++){
            for(int j=0;j<n;j++)if(j==q[i]||rng()%max(2,n)<1+t%12){
                col.push_back(j);a.push_back(j==q[i]?2.*n:rng()%2);
            }
            ptr.push_back(col.size());
        }
        HybridPattern d;d.p=p;d.q=q;
        require(d.checked(n,ptr.data(),col.data(),a.data(),t%2?0:10000),"guard");
        require(oracle(n,ptr,col,d)==d.work,"work");
        int thr=2+rng()%14,tail=t%2?rng()%(n+1):0;
        auto perm=paths(d,thr,1+t%2);
        changed+=p!=perm;
        auto z=relocate(d,perm);
        require(oracle(n,ptr,col,z)==d.work,"relocation");
        Prediction cost;require(cost.evaluate(z,tail,thr),"cost evaluation");
        Plan test;test.create(n,ptr.data(),col.data(),nullptr,nullptr,10,thr,tail,false,&z);
        require(cost.depth==test.depth&&cost.groups==int(test.nodes.size())&&cost.slots==test.symbolicNz&&
                cost.blocks==test.block_products&&cost.scalars==test.scalar&&cost.padded==test.padded&&
                cost.work==test.work&&cost.blockCount==test.numblocks,"prediction vs actual");
    }
    require(changed>10,"no nontrivial permutation");
    fprintf(stderr,"ok 1024 directed factorizations, %d topological changes, 1024 block plans\n",changed);
}
