"""Generate a separate post hoc research branch from the frozen source."""
from pathlib import Path as P
import sys,shutil
out=P(sys.argv[1])
def change(src,key,repl):
    assert src.count(key)==1,key
    return src.replace(key,repl)
def put(k,v):
    (out/k).write_text(v)
def read(k):
    return P(k).read_text()
def expand(src):
    return change(src,'n<1000000&&total','n<2000000&&total')
put('input.inc',expand(read('input.inc')))
put('reference.cpp',expand(read('reference.cpp')))
put('cpu.cpp',read('cpu.cpp'))
put('test.inc',read('recovery/test.inc'))
s=read('recovery/solver.cu')
s=change(s,'#include "assignment.h"','#include "assignment.h"\n#include "choice.h"')
s=change(s,'        fac=now();\n        printf("custom',r'''        if(automatic&&version==10)choose(n,r,j,pivotValues,d,tail,thr,frozen,tol);
        fac=now();
        printf("custom''')
# If the device rejects a pivot in the first solve, charge the CPU numerical
# pivot search and a complete new graph to that initial measurement.
a=s.index('            d=HybridPattern{};d.p.swap(')
b=s.index('        }\n    }\n#endif',a)
s=s[:a]+r'''            d=HybridPattern{};plan=Plan{};
            if(s){OK(CKTSO_DestroySolver(s));s=nullptr;}
            OK(CKTSO_CreateSolver(&s,&ip,&op));ip[2]=6;
            OK(CKTSO_Analyze(s,false,n,r,j,pivotValues,threads));
            OK(CKTSO_Factorize(s,pivotValues,false));
            OK(CKTSO_SortFactors(s,true));
            tail=0;
            plan.create(n,r,j,s,op,version,thr,tail,true,nullptr);
            made=now();
            printf("replanned elapsed=%.6f numerical=1\n",made-again);
'''+s[b:]
put('v.cu',s)
p=read('panel_v10.cuh')
a=p.index('    #pragma unroll\n    for(int k=0;k<16;k++)')
b=p.index('    if(!lane&&bad)')
p=p[:a]+'    if constexpr(MODE==4){\n'+read('delta/pairs.inc')+'\n    }else{\n'+p[a:b]+'    }\n'+p[b:]
p+=r'''
__global__ void pairedPanels(Context g,int first,int last){
    int i=first+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(i>=last)return;
    Tile a=g.panels[i];
    panel16<4>(g,g.nodes[a.node],a.block);
}
'''
put('panel_v10.cuh',p)
e=read('recovery/engine.cuh')
e=change(e,'#include "single.cuh"','#include "single.cuh"\n#include "chain.cuh"')
e=change(e,'    vector<int> levelPtr;',r'''    vector<int> levelPtr;
    int suffix=0,clusterMode=0,pairMode=0;
    Node *reverseOrder=nullptr;''')
e=change(e,'        if(guard){\n            quality.tolerance',r'''        pairMode=!rescue?tune("PAIR_PANEL",0):0;
        clusterMode=tune("CHAIN",0);
        require((clusterMode==0||clusterMode==4||clusterMode==8)&&pairMode>=0&&pairMode<=2,"experimental modes");
        if(g.packed&&clusterMode&&soloBack){
            vector<Node> last;
            for(int l=int(p.batches.size())-1;l>=0;l--){
                auto b=p.batches[l];
                if(b.finish-b.begin!=1)break;
                Node z=p.nodes[p.order[b.begin]];
                if(z.s<=1)break;
                last.push_back(z);
            }
            if(last.size()>=4){reverseOrder=put(last);suffix=int(last.size());}
        }
        printf("extension pair=%d cluster=%d suffix=%d\n",pairMode,clusterMode,suffix);
        if(guard){
            quality.tolerance''')
e=change(e,'                if(owner==3)ownerPanel',r'''                if(pairMode)ownerPanel<4><<<size,32*panelWarps,0,stream>>>(g,z);
                else if(owner==3)ownerPanel''')
e=change(e,'                groupPanel<<<size,',r'''                if(pairMode==2)pairedPanels<<<size,32*panelWarps,0,stream>>>(g,b.panels,b.end);
                else groupPanel<<<size,''')
e=change(e,'        for(int l=int(h->batches.size())-1;l>=0;l--){',r'''        if(suffix){
            if(clusterMode==8)pairCluster<<<8,256,0,stream>>>(g,reverseOrder,suffix);
            else tailCluster<<<4,256,0,stream>>>(g,reverseOrder,suffix);
        }
        for(int l=int(h->batches.size())-1-suffix;l>=0;l--){''')
put('engine.cuh',e)
