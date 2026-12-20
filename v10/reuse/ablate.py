from common import *
from random import Random
jobs=[]
def job(key,exe='rec47/coupled',cpu=16,opts='',route='dynamic',warm=True,**extra):
 if warm:extra['H2_PREDICT']='anchor'
 jobs.append((key,dict(backend='stats',clients=cpu,binpath=exe,extra=extra,route=route,opts=opts)))
mode=sys.argv[2]
rng=Random(241+int(socket.gethostname()[-1]))
if mode=='bypass':
 for t in range(3):
  start=len(jobs)
  for b in [0,1]:
   opts='bypass=1'if b else ''
   for pred in [0,1]:
    extra={'H2_TRANSFER':'1'}if pred else {}
    job(f'warm{b}p{pred}',opts=opts,**extra)
   job(f'cold{b}',opts=opts,warm=False)
  block=jobs[start:];rng.shuffle(block);jobs[start:]=block
elif mode=='profile':
 for i in range(5):
  start=len(jobs)
  for k in ['serial','static','dynamic']:
   if i and k=='serial':continue
   for p in [0,1]:
    key=k+str(p);kw={'H2_TRANSFER':'1'}if p else {}
    job(key,cpu=1 if k=='serial'else 16,route='static'if k=='static'else 'dynamic',**kw)
  block=jobs[start:];rng.shuffle(block);jobs[start:]=block
else:raise ValueError(mode)
run_trials(sys.argv[1],jobs)
