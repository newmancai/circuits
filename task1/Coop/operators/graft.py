import sys,shutil
from pathlib import Path
src=Path(sys.argv[1])/'src'
shutil.copytree('x2src',src,dirs_exist_ok=True)
for name in ['ops.cuh','replay.inc']:shutil.copyfile('operators/'+name,src/name)
def edit(file,items):
 t=(src/file).read_text()
 for a,b in items:
  assert t.count(a)==1,(file,a)
  t=t.replace(a,b)
 (src/file).write_text(t)
edit('engine.cuh',[('struct Engine {','#include "ops.cuh"\nstruct Engine {\n    Operators ops;'),
 ('g.left=alloc<double>(p.li.size());','g.left=alloc<double>(p.li.size()+256);\n        OK(cudaMemset(g.left,0,8*(p.li.size()+256)));'),
 ('g.out=alloc<double>(p.ui.size());','g.out=alloc<double>(p.ui.size()+256);\n        OK(cudaMemset(g.out,0,8*(p.ui.size()+256)));'),
 ('        if(graph){','        ops.init(*this,p);\n        if(graph){'),
 ('if(solo&&b.finish==b.begin+1&&z.s>1){','if(ops.apply(k-1)){} else if(solo&&b.finish==b.begin+1&&z.s>1){')])
edit('test.inc',[('engine.probe(a,m,b,x);verify();','engine.probe(a,m,b,x);verify();engine.ops.replay();')])
