import sys,shutil
from pathlib import Path
d=Path(sys.argv[1]);src=d/'src'
shutil.copytree('x2src',src,dirs_exist_ok=True)
def edit(file,items):
 t=(src/file).read_text()
 for a,b in items:
  assert t.count(a)==1,(file,a)
  t=t.replace(a,b)
 (src/file).write_text(t)
if sys.argv[2]=='peer':
 t=(src/'single.cuh').read_text()
 t=t[t.index('template<bool WRITE>'):t.index('template<bool WRITE> __global__')]
 (src/'peer_inner.cuh').write_text(t.replace('mmaUpdate','peerMma').replace('send(g,','peerSend(g,'))
 shutil.copyfile('multi/peer.cuh',src/'peer.cuh')
 edit('engine.cuh',[('struct Engine {','#include "peer.cuh"\nstruct Engine {\n    Peers peers;'),
     ('        if(graph){','        peers.init(g,p,stream);\n        if(graph){'),
     ('if(solo&&b.finish==b.begin+1&&z.s>1){','if(peers.submit(b,z,atomicOnly)){} else if(solo&&b.finish==b.begin+1&&z.s>1){')])
elif sys.argv[2]=='pool':
 shutil.copyfile('multi/pool.inc',src/'test.inc')
 edit('v.cu',[('int main(int argc,char**argv){','#include <thread>\n#include <atomic>\n#include <pthread.h>\nint main(int argc,char**argv){')])
else:raise ValueError(sys.argv)
