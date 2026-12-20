"""Graft the branch scheduler on a locked X2 build. No new numerical solver."""
import sys,shutil
from pathlib import Path
src=Path(sys.argv[1])/'src'
shutil.copytree('x2src',src,dirs_exist_ok=True)
for file in ['branch.cuh','partition.h']:shutil.copyfile('multi/'+file,src/file)
t=(src/'engine.cuh').read_text()
a=t.index('        samples.begin();',t.index('    void launch(cudaEvent_t'))
b=t.index('        int k=0;\n        for(auto &b:h->batches)',a)
c=t.index('        if(ev)OK(cudaEventRecord(ev[2]',b)
front=t[a:b]
loop=t[b:c].replace('        int k=0;\n        for(auto &b:h->batches){','''        for(int li=lo;li<hi;li++){
            auto &b=batches[li];if(b.panels==b.end)continue;
            int k=li;''')
t=t.replace('    void backward(Context g){','''    void inputPart(){ cudaEvent_t *ev=nullptr;
'''+front+'''    }
    void forwardPart(Context g,Refill *panelJobs,const vector<Batch>&batches,int lo,int hi){
'''+loop+'''    }
    void backward(Context g,int stop=0){''').replace('-suffix-bandDepth;l>=0;l--){','-suffix-bandDepth;l>=stop;l--){')
assert t.count('l>=stop;')==1
(src/'engine.cuh').write_text(t+'\n#include "branch.cuh"\n')
t=(src/'test.inc').read_text()
t=t.replace('Engine engine;','BranchEngine engine;').replace('cudaHostRegisterDefault','cudaHostRegisterPortable')
(src/'test.inc').write_text(t)
