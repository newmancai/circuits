"""Simulate *all* cases. Test deployment includes validation and cold-start.
References are accessed by check() only after each timed batch has stopped."""
from pathlib import Path
import sys,random,os
sys.path.insert(0,str(Path('reuse').resolve()))
sys.path.insert(0,str(Path('sweep').resolve()))
import common as c
from common import run_trials
p=Path(sys.argv[1]);mode=sys.argv[2];v=sys.argv[3]
rng=random.Random(20261219)
jobs=[]
if mode.startswith('mb'):
 from scheduler import configure
 configure(c)
def trial(k,vec=0,cpu=16,n=100,guide=False,route='dynamic',cards=0,cold=False,**extra):
 opts=dict(H2_VECTOR=str(vec),**extra)
 if not cold:opts.update(H2_PREDICT='anchor')
 if guide:opts.update(H2_TRANSFER=str(float(guide)))
 jobs.append((k,dict(backend='stats',clients=cpu,binpath=v+'/client',n=n,extra=opts,route=route,cards=cards,service=v+'/broker')))
if mode=='smoke':
 for a in range(3):trial('unit'+str(a),a,cpu=1,n=4,H2_DEBUG='1',H2_RECORD='2')
 for g in [0,1]:
  for a in range(3):trial('load%dg%d'%(a,g),a,guide=g,H2_DEBUG='1')
elif mode=='batch':
 for rep in range(5):
  pairs=[(i,g)for i in [0,1,2]for g in [0,1]]
  rng.shuffle(pairs)
  for a,g in pairs:trial('load%dg%d'%(a,g),a,guide=g)
 for a in [0,2]:trial('serial'+str(a),a,cpu=1)
elif mode=='best':
 for rep in range(7):
  tests=[(i,g)for i in [0,2]for g in [0,1]]
  rng.shuffle(tests)
  for a,g in tests:trial('load%dg%d'%(a,g),a,guide=g)
  jobs.append(('stock',dict(backend='klu',clients=16,binpath='ngonline/orig',n=100)))
elif mode=='shape':
 for rep in range(4):
  tests=[(n,g)for n in [12,14,15,16,17,18,20,24,32]for g in [0,1]]
  rng.shuffle(tests)
  for cpu,g in tests:trial('cpu%dg%d'%(cpu,g),2,cpu=cpu,guide=g)
elif mode in ('rescue','rescue2'):
 for rep in range(3 if mode=='rescue' else 1):
  tests=[(i,j,u)for i,j,u in [(0,0,0),(8,0,0),(16,0,0),(12,3,0),(6,2,0),(0,2,0),(0,0,2),(12,0,5)]]
  rng.shuffle(tests)
  for lim,b,u in tests:
   trial(f'lim{lim}p{b}i{u}',2,guide=1,H2_LIMIT=str(lim),H2_PROTECT=str(b),H2_BEGIN=str(u))
elif mode.startswith('mb'):
 def service(n=100,cpu=16,g=1,cap=8,workers=8,fixed=0,guide=1,delay=0,aff=0,spin=0,k=''):
  if not k:k=f'n{n}g{g}c{cpu}cap{cap}w{workers}f{fixed}p{guide}d{delay}a{aff}s{spin}'
  trial(k,3,cpu=cpu,n=n,guide=guide,cards=g,H2_CAP=str(cap),H2_FIXED=str(fixed),
        H2_STATIONS=str(workers),H2_HOLD=str(delay),H2_AFFINITY=str(aff),H2_MB_SPIN=str(spin))
 if mode=='mbsmoke':
  service(8,8,0,4,3)
  service(8,8,1)
  service(8,8,2)
  service(100,16,0,4,8)
  service(100,16,1)
 elif mode=='mbcpu':
  for rep in range(3):
   tests=[(n,cap,workers,f)for n in [16,32]for cap,workers,f in [(1,10,0),(4,8,0),(4,12,0),(4,8,1),(8,8,0)]]
   rng.shuffle(tests)
   for n,cap,workers,f in tests:service(cpu=n,g=0,cap=cap,workers=workers,fixed=f)
   trial('direct',2,guide=1)
 elif mode in ('mbgpu','mbgpu8'):
  for rep in range(3):
   tests=[(g,cap,fix,aff)for g in ([8]if mode=='mbgpu8'else [1,2,4])for cap,fix,aff in [(8,0,0),(8,1,0),(8,0,20)] if g!=1 or (fix==0 and aff==0)]
   if mode=='mbgpu':tests+=[(1,1,0,0),(1,16,0,0)]
   rng.shuffle(tests)
   for g,cap,f,aff in tests:service(g=g,cap=cap,fixed=f,aff=aff)
   trial('direct',2,guide=1)
 else:raise ValueError(mode)
else:raise ValueError(mode)
run_trials(p,jobs)
