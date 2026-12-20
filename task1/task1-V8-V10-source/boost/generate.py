"""More conservative ordering, independent dense storage extent and cached corrections."""
from pathlib import Path as P
import sys,runpy
out=P(sys.argv[1])
state=runpy.run_path('delta/generate.py',run_name='__main__')
read,change,put=[state[k] for k in ['read','change','put']]
z=read('delta/choice.h')
z=change(z,'                consider(k+1,z,true);',r'''                if(z.prefix<n&&z.swapped*200LL>z.prefix&&z.work<120000000LL&&tune("CAREFUL",1)){
                    HybridPattern full;
                    full.p=z.p;full.q=z.q;
                    if(!full.checked(n,r,j,a,450000000LL,tol,min(19000000,int(initial.slots*2.25+100000)))||full.prefix<n)continue;
                    printf("rechecked id=%d prefix=%d prior=%d swaps=%d\n",k+1,full.prefix,z.prefix,full.swapped);
                    z=move(full);
                }
                consider(k+1,z,true);''')
z=change(z,'    if(!mode||n<12000',r'''    if(mode==1&&base.prefix<n&&base.swapped*100LL>base.prefix&&base.work<100000000LL){
        printf("caution prefix=%d swaps=%d\n",base.prefix,base.swapped);
        return;
    }
    if(!mode||n<12000''')
put('choice.h',z)
h=read('planner.h')
h=change(h,'int width=min(n,min(tail,16384));',r'''int requested=getenv("STORAGE")?atoi(getenv("STORAGE")):tail;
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
            int width=min(n,min(requested,16384));''')
h=change(h,'if(occupied*6>=int64_t(width)*width||getenv("FORCE_RECT"))','if(width>0&&(occupied*6>=int64_t(width)*width||getenv("FORCE_RECT")))')
put('planner.h',h)
k=read('kernels.cuh')
k=change(k,'template<bool DIRECT> __global__ void panel','template<bool DIRECT,bool DEFER=false> __global__ void panel')
k=change(k,'    #pragma unroll\n    for(int k=0;k<16;k++){\n        double d=__shfl_sync(FULL,a[k],k);',r'''    int invalid=0;
    #pragma unroll
    for(int k=0;k<16;k++){
        double d=__shfl_sync(FULL,a[k],k);''')
k=change(k,'        if(!isfinite(d)||fabs(d)<=1.e-30){\n            if(!lane)',r'''        if(DEFER){
            if(!isfinite(d)||!(fabs(d)>1.e-30))invalid|=1<<k;
        }else if(!isfinite(d)||fabs(d)<=1.e-30){
            if(!lane)''')
k=change(k,'    if(!DIRECT){',r'''    if(DEFER&&!lane&&invalid)atomicCAS(g.fail,0,z.start+__ffs(invalid));
    if(!DIRECT){''')
put('kernels.cuh',k)
e=read(out/'engine.cuh')
e=change(e,'#include "refine.cuh"','#include "refine.cuh"\n#include "fix.cuh"')
e=change(e,'    Node *reverseOrder=nullptr;',r'''    Node *reverseOrder=nullptr;
    int *cacheJobs=nullptr,cacheCount=0;
    Tile *singletons=nullptr;int singles=0;
    double *inv=nullptr;bool defer=false;''')
e=change(e,'        if(guard){\n            quality.tolerance',r'''        defer=tune("DEFER_PIVOTS",1);
        if(guard){
            if(tune("EXACT_ZEROS",1)){
                vector<Tile> v;vector<int> hit(p.n);
                for(int i=0;i<p.n;i++)if(ap[i+1]==ap[i]+1){
                    int col=ai[ap[i]];
                    require(hit[col]++==0,"singular singleton rows");
                    v.push_back({i,ap[i]});
                }
                singles=v.size();if(singles)singletons=put(v);
            }
            if(tune("CACHE_DIAG",1)&&p.numblocks>0){
                vector<int> ids;
                for(int k=0;k<int(p.nodes.size());k++)if(p.nodes[k].s>1)ids.push_back(k);
                cacheJobs=put(ids);cacheCount=ids.size();
                inv=alloc<double>(p.diag.size());
            }
            quality.tolerance''')
e=change(e,'    void residual(){',r'''    void residual(){
        if(singles)restoreForcedZeros<<<(singles+255)/256,256,0,stream>>>(g,quality,singletons,singles);''')
e=change(e,'            }else if(direct)panel<true>',r'''            }else if(direct&&defer)panel<true,true><<<(b.end-b.panels+3)/4,128,0,stream>>>(g,b.panels,b.end);
            else if(direct)panel<true>''')
e=change(e,'        resetResidual<<<',r'''        if(cacheCount)diagCache<<<(cacheCount+3)/4,128,0,stream>>>(g,cacheJobs,cacheCount,inv);
        resetResidual<<<''')
e=change(e,'            solveResidual<<<',r'''            if(cacheCount)correctionBatch<<<(count+3)/4,128,0,stream>>>(g,quality,corrPtr[l],corrPtr[l+1],inv);
            else solveResidual<<<''')
put('engine.cuh',e)
