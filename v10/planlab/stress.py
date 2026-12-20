"""Stress with disjoint generated tables. Compare with fresh original NGSPICE.
When stock aborts, reorder the successful rows to run them in one invocation.
Probe every stock failure separately. No truncated batch contributes to timings.
"""
import sys,os,random,json,csv,hashlib,socket,copy,time
from pathlib import Path as P
sys.path.insert(0,str(P('engine').resolve()))
import variation
import importlib.util
spec=importlib.util.spec_from_file_location('plan_cmp',P('planlab/compare.py'))
_m=importlib.util.module_from_spec(spec);spec.loader.exec_module(_m)
u,choices=_m.u,_m.choices
import plan
def samples(kind):
 a=random.Random(20261220).sample(range(1000000,9999999),16)
 b=random.Random(18490201).sample(range(1000000,9999999),24)
 assert not set(a)&set(b)
 if kind=='sanity':return [('local',2593880),('local',4798492),('mix',b[-1])]
 if kind=='previous':return [('local',i)for i in a]
 if kind=='unseen':return [('local'if j<12 else 'mix',i)for j,i in enumerate(b)]
 if kind=='stress':return samples('previous')+samples('unseen')
 if kind=='reuse':return [(m,j) for j in b[:5]for m in ('permute','clone25','clone50','clone66')]
 raise ValueError(kind)
def experiment(folder,kind,seed,methods):
 d=folder/(kind+str(seed));d.mkdir()
 table=d/'table';desc=variation.derive(table,kind,seed)
 opts=choices()
 rng=random.Random(seed+1741+sum(map(ord,socket.gethostname())))
 trial=methods.copy();rng.shuffle(trial)
 jobs=[(k,opts[k])for k in ['stock',*trial]]
 (d/'jobs.json').write_text(json.dumps(jobs))
 idx=list(range(1,101))
 name=lambda j:f'test_{j:03d}_tran.out'
 base=d/'stock'
 elapsed={}
 def sim(k,active,suffix=''):
  args=copy.deepcopy(opts[k])
  extra=args.get('extra',{})
  if 'H2_WINDOW'in extra:extra['H2_WINDOW']=str(min(len(active),int(extra['H2_WINDOW'])))
  start=time.perf_counter_ns()
  try:
   return u.h.batch(d/(k+suffix),clients=min(len(active),16),n=len(active),root=table,**args)
  finally:
   elapsed[k+suffix]=(time.perf_counter_ns()-start)*1e-6
 failed=[];ref=None
 try:ref=sim('stock',idx)
 except RuntimeError as e:
  failed=[j for j in idx if not (base/name(j)).exists()]
  assert 0<len(failed)<100
  for j in failed:
   log=(base/f'test_{j:03d}.log').read_text(errors='replace')
   assert 'aborted'in log
  print('INCOMPLETE_STOCK',kind,seed,failed,flush=True)
 active=[j for j in idx if j not in failed]
 old=plan.read_table
 def ordered(src):
  a,p,v,z=old(src)
  return a,p,[v[i-1]for i in order],z
 status={}
 if failed:plan.read_table=ordered
 obs=[]
 try:
  for k in trial:
   if failed:
    order=failed+active
    try:sim(k,failed,'_noscore');status[k]='finished_without_reference'
    except RuntimeError as e:status[k]='failed_as_stock'
   order=active+failed
   value=sim(k,active)
   case=[]
   for j,orig in enumerate(active,1):
    b=(base/name(orig)).read_bytes();w=(d/k/name(j)).read_bytes()
    x=value['runs'][j-1]
    assert x['checked_points']==x['points'] and x['no_solve']==0 and x['accepted_eta']<=1.e-10
    detail=dict(method=k,original_index=orig,index=j,reference=hashlib.sha256(b).hexdigest(),candidate=hashlib.sha256(w).hexdigest(),exact=b==w)
    if b!=w:detail.update(u.metrics(b,w))
    case.append(detail)
   obs+=case
   print('TEST',k,kind,seed,len(active),sum(x['exact']for x in case),round(value['full_ms'],3)if not failed else '-',flush=True)
 finally:plan.read_table=old
 report=dict(host=socket.gethostname(),input=desc,methods=trial,failed=failed,status=status,cases=obs,elapsed_ms=elapsed)
 (d/'report.json').write_text(json.dumps(report))
 return report
def main(d,mode='stress',experiments='kf,KDC'):
 d=P(d)
 assert len(os.sched_getaffinity(0))==16
 methods=experiments.split(',');assert 'stock'not in methods and len(set(methods))==len(methods)
 u.fast.patch()
 expected=samples(mode)
 (d/'inputs.json').write_text(json.dumps(dict(methods=methods,samples=expected)))
 r=[experiment(d,m,s,methods)for m,s in expected]
 print('STRESS_DONE',len(r),'total',len(r)*100,'stock_failed',sum(len(y['failed'])for y in r),'mismatches',sum(not x['exact']for y in r for x in y['cases']),flush=True)
if __name__=='__main__':main(*sys.argv[1:])
