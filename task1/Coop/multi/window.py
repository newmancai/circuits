"""Schedule a shared trunk, independent interval, common separator and reverse traversal."""
from pathlib import Path
import sys
d=Path(sys.argv[1])
root=d/'src'
def load(name):
 global path,t
 path=root/name;t=path.read_text()
def change(a,b,n=1):
 global t
 assert t.count(a)==n,(path,a,t.count(a))
 t=t.replace(a,b)
def save():path.write_text(t)
load('partition.h')
change('int cut=0,cards=0;','int cut=0,cards=0,low=0;')
change('int chosen=tune("CUT_LEVEL",0);','int chosen=tune("CUT_LEVEL",0);low=tune("FIRST_LEVEL",0);\n        require(low>=0&&low<maxcut&&(!chosen||chosen>low),"start");')
change('for(int k=0;k<maxcut;k++){','for(int k=low;k<maxcut;k++){',2)
change('if(p.nodes[h].level<cut)','if(p.nodes[h].level>=low&&p.nodes[h].level<cut)',4)
change('printf("partition cards=',r'''printf("trunk levels=%d\n",low);printf("partition cards=''')
save()
load('branch.cuh')
change('if(p.source[j]>=0&&(row||f.owner[f.node[p.col[j]]]==id))populated.push_back(j);',
'''if((!f.low?p.source[j]>=0:p.nodes[f.node[i]].level>=f.low&&p.nodes[f.node[p.col[j]]].level>=f.low)
                            &&(row||f.owner[f.node[p.col[j]]]==id))populated.push_back(j);''')
change('    void down(double* x){','    void down(double* x,int lo,int hi){')
change('for(int l=int(selected.size())-1;l>=0;l--){','for(int l=hi-1;l>=lo;l--){')
save()
load('next.cuh')
change('f.build(p,ng,int(p.batches.size())-bandDepth);',r'''f.build(p,ng,int(p.batches.size()));
        require(sp||!f.low,"interior cut requires sparse inputs");
        while(!parts.empty()&&parts.back().bottom<f.cut)parts.pop_back();
        bandDepth=parts.empty()?0:int(p.batches.size())-parts.back().bottom;
        printf("tailbands keep=%zu depth=%d\n",parts.size(),bandDepth);''')
change('        if(refine||sp)OK(cudaEventRecord(inputsReady,stream));',r'''        if(f.low){
            if(refine)improve(slices[0],0,f.low,true);
            else forwardPart(g,panelJobs,h->batches,0,f.low);
        }
        if(refine||sp)OK(cudaEventRecord(inputsReady,stream));''')
change('if(refine)improve(v,0,f.cut,true);else e->forwardPart(v.c,v.flat,v.selected,0,f.cut);',
       'if(refine)improve(v,f.low,f.cut,i||!f.low);else e->forwardPart(v.c,v.flat,v.selected,f.low,f.cut);')
change('slices[0].down(target.x);','slices[0].down(target.x,f.low,f.cut);')
change('v.down(v.c.x);','v.down(v.c.x,f.low,f.cut);')
change('        if(ev)OK(cudaEventRecord(ev[3],stream));','        if(f.low)slices[0].down(target.x,0,f.low);\n        if(ev)OK(cudaEventRecord(ev[3],stream));')
save()
path=d/'run.py';t=path.read_text()
change(" elif mode=='branches':",r''' elif mode=='split':
  for g in [2,4]:
   for sparse,delta in [(1,2),(1,1),(0,1),(0,2)]:
    add(c,'branches',g,0,SPARSE_INPUT=sparse,DELTA=delta)
  if c=='twotone':
   for lo,hi in [(1,10),(10,47),(12,47),(15,47),(10,43),(20,47),(10,35),(5,29)]:
    for delta in [1,2]:add(c,'branches',2,0,FIRST_LEVEL=lo,CUT_LEVEL=hi,DELTA=delta)
 elif mode=='branches':''')
path.write_text(t)
