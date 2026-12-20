"""Allow the same pivot-triggered new matching and full reanalysis on all peers.
All peers and all failed attempts are included in the first-call timer."""
import sys
from pathlib import Path
d=Path(sys.argv[1])
p=d/'src'
t=(p/'next.cuh').read_text()
def change(a,b,count=1):
 global t
 assert t.count(a)==count,(a,t.count(a))
 t=t.replace(a,b)
change('struct BranchEngine : Engine {',r'''static inline void peerEnable(int k){
    int dev=-1,access=0;
    OK(cudaGetDevice(&dev));OK(cudaDeviceCanAccessPeer(&access,dev,k));
    require(access,"peer access unavailable on requested GPU pair");
    auto r=cudaDeviceEnablePeerAccess(k,0);
    if(r==cudaErrorPeerAccessAlreadyEnabled){(void)cudaGetLastError();return;}
    OK(r);
}
struct BranchEngine : Engine {''')
change('OK(cudaDeviceEnablePeerAccess(i,0));','peerEnable(i);')
change('OK(cudaDeviceEnablePeerAccess(0,0));','peerEnable(0);')
change('&&ng<=min(num,8)&&!rescue','&&ng<=min(num,8)')
change('ap,ai,scale,false);','ap,ai,scale,rescue);',3)
change('            if(st[0]||k>=irLimit){',r'''            if(st[0]&&canReplan&&calls==1)throw Replan{st[0]};
            if(st[0]||k>=irLimit){''')
change('        require(guard&&g.packed',r'''        require(guard&&g.packed''')
(p/'next.cuh').write_text(t)
# The benchmark includes a synthetic b for forward-error measurements. The
# solver accepts caller-supplied B with no known x or test-only construction.
v=(p/'v.cu').read_text()
t=(p/'solve.cu').read_text()
a=v.index('future<void> cudaInit=')
change('future<void> cudaInit=async(launch::async,[](){OK(cudaSetDevice(0));OK(cudaFree(nullptr));});',
       v[a:v.index('    });',a)+7])
change('            Engine engine;','            BranchEngine engine;')
(p/'cooperate.cu').write_text(t)
# Every configuration here has an explicit manifest. Do not confuse
# five middle-interval runs with a general automatic-placement result.
t=(d/'run.py').read_text()
change(" elif mode=='branches':",r''' elif mode=='interior':
  assert c=='twotone'
  for r in range(5):
   add(c,'branches',1,r)
   for low,high in [(10,47),(15,47)]:add(c,'branches',2,r,FIRST_LEVEL=low,CUT_LEVEL=high,DELTA=1)
 elif mode in ['robust','wide','repeat8','stress4']:
  for r in range(3):
   for g in ([8] if mode=='repeat8' else [1,2,4,8] if mode=='wide' else [1,2,4]):
    add(c,'branches',g,r)
 elif mode=='branches':''')
change("'perturb' if k=='pool'", "'perturb' if k=='pool' or mode=='stress4'")
(d/'run.py').write_text(t)
compile(t,'runner','exec')
