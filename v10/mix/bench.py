"""All requests are live BSIM4v5 loads. No trajectory preloading.
Default fairness control uses independent original DC on all workers."""
from pathlib import Path as P
import sys,os,random,subprocess as sp,socket
sys.path[:0]=[str(P(x).resolve())for x in ('reuse','sweep','devices5')]
import common as c
from scheduler import configure
configure(c)
def main(dest,exe,mode,reps):
 rng=random.Random(7836+sum(map(ord,socket.gethostname())))
 jobs=[]
 assert len(os.sched_getaffinity(0))==16
 for it in range(int(reps)):
  tests=[]
  def task(k,g=0,mix=0,workers=8,cap=8,streams=1,clients=16,n=100,delay=0,span=0,fixed=0,local=0,fleet=0,carry=0,affinity=0):
   cfg=dict(H2_VECTOR=2 if local else 3,H2_MIX=mix,H2_HOLD=delay,H2_AFFINITY=0,H2_CAP=cap,H2_FIXED=fixed,H2_STREAMS=streams,H2_STATIONS=workers,H2_MB_SPIN=0,H2_SPANS=span,H2_BEGIN=2)
   if fleet or carry:cfg.update(H2_FLEET=fleet,H2_CARRY=carry,H2_AFFINITY=affinity)
   tests.append((k,dict(backend='stats',clients=min(clients,n),binpath=exe+'/client',n=n,extra={a:str(b) for a,b in cfg.items()},route='dynamic',cards=g,service=exe+'/broker')))
  if mode=='unit':
   for m in range(4):task(f'mix{m}',mix=m,n=16,workers=2)
  elif mode=='cpu':
   for w in (4,8):
    for m in (0,1,2,3):
     task(f'm{m}w{w}',mix=m,workers=w)
   task('m2wait',mix=2,workers=4,delay=5)
   task('local',local=1)
  elif mode=='trace':
   for g in (0,1,2):
    task('trace'+str(g),g=g,span=1)
   task('traceCPU',mix=2,workers=4,span=1)
   task('tracePair',g=1,streams=2,span=1)
  elif mode=='dynamicwire':
   for g in (1,2,4,8):
    task(f'plain{g}',g=g,streams=2)
    task(f'wire{g}',g=g,carry=1,streams=2)
    if g>1:
     task(f'stick{g}',g=g,carry=1,streams=2,affinity=25)
     task(f'fixed{g}',g=g,carry=1,streams=2,fixed=1)
   task('local',local=1)
  elif mode in ('fleet','mini','fleet2'):
   for g in ([1,2]if mode=='mini'else[1,2,4,8]):
    if mode!='fleet2':
     task(f'base{g}',g=g)
     task(f'carry{g}',g=g,carry=1)
     task(f'rank{g}',g=g,fleet=1)
    task(f'both{g}',g=g,fleet=1,carry=1)
    task(f'duo{g}',g=g,fleet=1,carry=1,streams=2)
    if mode=='fleet2' and g>1:
     task(f'sticks{g}',g=g,fleet=1,carry=1,affinity=25)
     task(f'split{g}',g=g,fleet=1,carry=1,fixed=1)
  elif mode in ('gpu','short'):
   for n in ([1,2] if mode=='short' else [1,2,4,8]):
    for streams in (1,2):task(f'gpu{n}s{streams}',g=n,streams=streams)
    if n>1:task(f'fixed{n}',g=n,fixed=1)
   task('single',g=1,cap=1)
   task('local',local=1)
  else:raise ValueError(mode)
  rng.shuffle(tests);jobs.extend(tests)
 cards=max(x[1]['cards']for x in jobs)
 if cards:
  d=os.environ['CUDA_VISIBLE_DEVICES'].split(',')
  assert cards<=len(set(d))
  orig=c.run
  def checked(*a,**kw):
   count=kw['cards']
   if count and sp.check_output(['nvidia-smi','-i',','.join(d[:count]),'--query-compute-apps=pid','--format=csv,noheader']).strip():
    raise RuntimeError('GPU busy')
   return orig(*a,**kw)
  c.run=checked
 c.run_trials(dest,jobs)
if __name__=='__main__':main(*sys.argv[1:])
