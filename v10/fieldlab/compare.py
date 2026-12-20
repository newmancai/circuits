"""Control numeric path, core mask, input, output, and timing across bindings."""
from pathlib import Path as P
import json,os,sys,csv,math,re,statistics as st,socket,random
sys.path.insert(0,str(P('portable').resolve()))
import compare100 as u
def main(d,mode,rounds):
 folder=P(d);folder.mkdir(exist_ok=True)
 steps=dict(check='stock kf fold cache snapshot snapCache',full='stock kf fold cache snapshot snapCache snapFold',
           active='stock kf fold cache flags inline snapInline snapshot',
           quick='stock kf flags inline',
           final='stock kf cache inline snapshot snapCache snapInline')
 routes=steps.get(mode,mode.replace(',',' ')).split()
 assert 'stock'in routes and len(set(routes))==len(routes)
 choices=u.variants('cohort1',16)
 binaries={'fold':'field1','cache':'field1','snapFold':'field1','snapCache':'field1','flags':'field2','inline':'field3','snapInline':'field3'}
 for item,which in binaries.items():
  config=u.variants(which,16)['snapshot'if item.startswith('snap') else 'kf']
  if item.lower().endswith('cache'):config['extra']['H2_SHARE_FIXED']='1'
  choices[item]=config
 n=len(os.sched_getaffinity(0));assert n==16
 rng=random.Random(12831+sum(map(ord,socket.gethostname())))
 plan=[]
 for _ in range(int(rounds)):
  order=routes.copy();rng.shuffle(order)
  for key in order:plan.append([key,dict(n=100,clients=n,**choices[key])])
 (folder/'jobs.json').write_text(json.dumps(plan,indent=1))
 u.fast.patch()
 work=[]
 for i,(k,p)in enumerate(plan):
  loc=folder/f'{i:03d}--{k}'
  res=u.h.batch(loc,**p);r=res['runs']
  independent=[x for x in r if not x.get('share_clone')]
  if k in binaries:
   def total(x):return sum(q.get(x,0)for q in independent)
   print('DERIVED',k,'models',total('share_models'),'hit',total('share_fhit'),'miss',total('share_fmiss'),'fallback',total('native_fallback'),flush=True)
   if k!='flags':
    assert total('share_models')==len(independent)*46 and total('share_fhit')+total('share_fmiss')==total('share_models')
    if k.lower().endswith('cache'):assert total('share_fhit')>0
  work.append((k,loc))
 u.report(folder,work)
 for row in csv.DictReader((folder/'summary.csv').open()):
  assert int(row['exact'])==100,(row['experiment'],row['exact'])
 print('FINISHED')
if __name__=='__main__':main(*sys.argv[1:])
