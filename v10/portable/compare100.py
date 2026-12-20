"""Measure the original Public100 sweep, including inputs and process exits.
The simulator receives no baseline waveforms. Classification and all
reference comparisons run after the last measured batch in this process."""
import os,random,sys,statistics as st,math,json,csv,socket
from pathlib import Path as P
sys.path.insert(0,str(P('front').resolve()))
import fast,run as h
from waves import metrics
def variants(v,n):
 def full(**kw):
  conf=dict(H2_VECTOR=2,H2_BEGIN=2,H2_ONE=1,H2_DC_MODEL=1,H2_SHADOW=1,H2_VERIFY=3,H2_STRICT_RETRY=1)
  conf.update(kw)
  return dict(binpath=v+'/client',extra={k:str(a)for k,a in conf.items()if a is not None})
 def warm(**kw):
  return full(H2_PREDICT='anchor',H2_SEED=101,H2_HOMOTOPY=12,**kw)
 return dict(
  stock=dict(backend='klu',binpath='fork47/orig'),
  sparse=dict(backend='sparse',binpath='fork47/orig'),
  share=dict(backend='stats',binpath='fork47/coupled',extra={'H2_PREDICT':'anchor'}),
  fixed=dict(backend='stats',binpath='fork47/coupled',extra={'H2_PREDICT':'anchor'},route='static'),
  fork=full(H2_VECTOR=0,H2_SHADOW=0,H2_DC_MODEL=0),
  forkshare=full(H2_VECTOR=0,H2_SHADOW=0,H2_DC_MODEL=0,H2_PREDICT='anchor',H2_ONE=0),
  dc=full(H2_PREDICT='anchor',H2_ONE=0),
  anchor=full(H2_PREDICT='anchor'),early=warm(),
  strict=full(H2_EXACT=1),same=full(H2_EXACT=1,H2_FACTOR_CACHE=1),
  dclog=full(H2_EXACT=1,H2_DC_TRACE=1),
  pathlog=full(H2_EXACT=1,H2_DC_TRACE=1,H2_PATH_TRACE=1),
  **{f'escape{k}':full(H2_EXACT=1,H2_BRANCH=k) for k in range(1,10)},
  kf=full(H2_EXACT=1,H2_KF=1),checkKF=full(H2_EXACT=1,H2_KF=2),
  stripe=full(H2_EXACT=1,H2_KF=1,H2_STRIPE=1),
  priority=full(H2_EXACT=1,H2_KF=1,H2_GROUP=1),
  together=full(H2_EXACT=1,H2_KF=1,H2_GROUP=2),
  snapshot=full(H2_EXACT=1,H2_KF=1,H2_GROUP=3),
  snapshotCheck=full(H2_EXACT=1,H2_KF=2,H2_GROUP=3),
  **{f'kfescape{k}':full(H2_EXACT=1,H2_KF=1,H2_BRANCH=k) for k in range(1,21)},
  **{f'branch{k}':full(H2_EXACT=1,H2_KF=1,H2_BRANCH=k,H2_NEWTON_GUARD=2) for k in range(1,21)},
  **{f'pivot{k}':full(H2_EXACT=1,H2_KF=1,H2_BRANCH=k,H2_DC_TRACE=1) for k in (0,1,8,13)},
  reset=full(H2_EXACT=1,H2_SEED=101),
  **{f'reset{k}':full(H2_EXACT=1,H2_SEED=101,H2_HOMOTOPY=k) for k in (8,12,20,32,48)},
  **{f'trim{k}':full(H2_EXACT=1,H2_HOMOTOPY=k) for k in (8,12,20,32,48)},
  scalar=full(H2_EXACT=1)|{'binpath':'factor1/client'},
  mathcheck=full(H2_EXACT=1,H2_VERIFY_MATH=1),
  preciseDC=warm(H2_EXACT=1),preciseGuard=warm(H2_EXACT=1,H2_TRAN_TRY=16,H2_TRUST=10),
  fast=warm(H2_TRAN_TRY=16),
  forecast=warm(H2_TRAN_TRY=16,H2_TRANSFER=1,H2_LAYOUT=3),
  guard=warm(H2_TRAN_TRY=16,H2_TRUST=3),
  logfast=warm(H2_TRAN_TRY=16,H2_STEPS=1),
  **{f'br{k}':warm(H2_TRAN_TRY=16,H2_TRUST=k) for k in range(6,14)},
  **{f'long{k}':warm(H2_TRUST=k) for k in (6,7,9)},
  longguard=warm(H2_TRUST=2),guideguard=warm(H2_TRAN_TRY=16,H2_TRUST=3,H2_TRANSFER=1,H2_LAYOUT=3),
  probes=warm(H2_TRAN_TRY=16,H2_FACTOR_CACHE=2))
def jobs(exe,n,mode,reps):
 groups=dict(main='stock share strict fast forecast guard',
             snapshot='stock kf stripe priority together snapshot',
             cold='stock strict reset reset8 reset12 reset20 reset32 trim12 trim20 dclog',
             branch='stock strict escape1 escape2 escape3 escape4 escape5 escape6 escape7 escape8 escape9',
             factor='stock strict kf checkKF escape1 kfescape1 escape8 kfescape8',
             pivot='stock kf pivot0 pivot1 pivot8 pivot13 kfescape10 kfescape11 kfescape12 kfescape13 kfescape14 kfescape15',
             converge='stock kf strict kfescape1 kfescape16 branch16 branch17 branch18 branch19 branch20',
             trust='stock guard logfast br6 br7 br8 br9 long6 long7 long9',
             adapt='stock guard br10 br11 br12 br13 long6',
             validate='stock mathcheck strict scalar guard br10',
             aligned='stock strict scalar guard br10 preciseDC preciseGuard',
             smoke='stock guard strict',scale='stock share guard',
             ablate='stock fixed share fork forkshare dc anchor early strict fast forecast longguard guard guideguard',
             reuse='stock strict same fast probes forecast guard')
 choices=variants(exe,n)
 names=groups.get(mode,mode.replace(',',' ')).split()
 assert 'stock' in names and len(set(names))==len(names)
 rng=random.Random(468321+sum(map(ord,socket.gethostname())))
 lines=[]
 for _ in range(reps):
  block=names.copy();rng.shuffle(block)
  for k in block:lines.append((k,dict(n=100,clients=n,**choices[k])))
 return lines
def report(folder,order):
 native=[d for k,d in order if k=='stock']
 assert native
 memo={};rows=[];script={};reference=native[0]
 for k,d in order:
  record=json.loads((d/'result.json').read_text())
  assert len(record['runs'])==100
  vals=[]
  h.check(d,script)
  checks=json.loads((d/'check.json').read_text())
  for j,(s,b) in enumerate(zip(record['runs'],checks),1):
   assert s['idx']==s['row']==j==b['idx']==b['row']
   key=f'test_{j:03d}_tran.out'
   u=(reference/key).read_bytes();z=(d/key).read_bytes()
   if k=='stock':assert u==z
   if (j,b['output'])not in memo:memo[j,b['output']]=metrics(u,z)
   m=memo[j,b['output']]
   if record['backend']=='front':
    assert int(s['checked_points'])==int(s['points']) and s['no_solve']==0 and s['accepted_eta']<=1e-10
   vals.append(dict(idx=j,strict=u==z,script=b['official'],mae=m['mae'],corr=m['corr'],peak=m['peak'],
      uniform_mae=m['uniform_mae'],uniform_corr=m['uniform_corr'],archive_mae=b['mae'],
      archive_corr=b['corr'],hash=b['output'],native_hash=h.sha(reference/key),retry=s.get('retried',False)))
  (d/'delta.json').write_text(json.dumps(vals))
  pct=sorted(x['response_ms'] for x in record['runs'])
  rows.append(dict(experiment=k,folder=d.name,node=record['host'],cores=len(record['cores']),
   full_ms=record['full_ms'],throughput=100000/record['full_ms'],p95=pct[94],p99=pct[98],
   retries=sum(x['retry']for x in vals),script=sum(x['script']for x in vals),
   exact=sum(x['strict']for x in vals),native=sum(x['mae']<.001 and x['corr']>.9 for x in vals),
   uniform=sum(x['uniform_mae']<.001 and x['uniform_corr']>.9 for x in vals),
   max_native_mV=max(x['mae']for x in vals)*1000,max_uniform_mV=max(x['uniform_mae'] for x in vals)*1000,
   archive=sum(x['archive_mae']<.001 and x['archive_corr']>.9 for x in vals)))
 with (folder/'summary.csv').open('w',newline='')as f:
  o=csv.DictWriter(f,fieldnames=list(rows[0]));o.writeheader();o.writerows(rows)
 print('variant  median_ms  range_ms   min_pass(script/native/uniform/archive)   max_retry',flush=True)
 for k in sorted({r['experiment']for r in rows}):
  a=[r for r in rows if r['experiment']==k]
  t=[r['full_ms']for r in a]
  print('%-12s %.3f [%.3f,%.3f]'%(k,st.median(t),min(t),max(t)),*[min(y[q]for y in a)for q in ('script','native','uniform','archive')],max(r['retries']for r in a))
def main(folder,exe='align1',mode='main',reps='3'):
 d=P(folder);n=len(os.sched_getaffinity(0))
 assert 1<=n<=100 and 1<=int(reps)<=50
 plan=jobs(exe,n,mode,int(reps))
 if any(set(args.get('extra',{}))&{'H2_GROUP','H2_STRIPE'} for _,args in plan):
  if 'void hh_checkpoint(void)' not in P(exe,'fork.inc').read_text():
   raise ValueError('Use WITH_SNAPSHOT=1 for the build and NG_ENGINE=cohort1 to run the checkpoint study')
 (d/'jobs.json').write_text(json.dumps(plan,indent=1))
 fast.patch();order=[]
 for k,(label,params) in enumerate(plan):
  dest=d/f'{k:03d}--{label}'
  trace=h.batch(dest,**params)
  if label in ('snapshot','snapshotCheck'):
   print('CLONE GROUPS',sum(bool(q.get('share_clone'))for q in trace['runs']),'COLD',sum(bool(q.get('share_cold'))for q in trace['runs']),flush=True)
  order.append((label,dest))
 print('SIMULATION_DONE',flush=True)
 report(d,order)
 fast.test()
 print('FINISHED',flush=True)
if __name__=='__main__':main(*sys.argv[1:])
