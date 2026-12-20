"""End-to-end warm and cold measurements. No reads of baseline or golden
during simulation. Every variant verifies ALL outputs after timing."""
from pathlib import Path as P
import sys,random,os
sys.path.insert(0,str(P('front').resolve()))
import fast
import run as h
def tests(v,mode,reps):
 rng=random.Random(12646)
 result=[]
 for rep in range(reps):
  jobs=[]
  def add(name,n=100,clients=16,vec=2,dc=1,pred=1,guide=0,layout=3,path=v,**kw):
   cfg=dict(H2_VECTOR=str(vec),H2_BEGIN='2',H2_ONE='1',H2_DC_MODEL=str(dc))
   if pred:cfg['H2_PREDICT']='anchor'
   if guide:cfg.update(H2_TRANSFER=str(guide),H2_LAYOUT=str(layout))
   cfg.update({k:str(x)for k,x in kw.items()})
   jobs.append((name,dict(n=n,clients=min(n,clients),binpath=path+'/client',extra=cfg)))
  if mode=='factor':
   for f in (0,1,2):
    add('shared'+str(f),H2_SHADOW=1,H2_VERIFY=3,H2_STRICT_RETRY=1,H2_SEED=101,H2_HOMOTOPY=12,H2_TRAN_TRY=16,H2_FACTOR_CACHE=f)
   for f in (0,1):
    add('strict'+str(f),pred=0,H2_SHADOW=1,H2_VERIFY=3,H2_STRICT_RETRY=1,H2_EXACT=1,H2_FACTOR_CACHE=f)
  elif mode=='trust':
   cfg=dict(H2_STRICT_RETRY=1,H2_HOMOTOPY=12,H2_SEED=101,H2_SHADOW=1,H2_VERIFY=3)
   for k in (0,1,2,3,4):
    add(f'trust{k}',H2_TRUST=k,**cfg)
   for k in (3,4):
    add(f'short{k}',H2_TRUST=k,H2_TRAN_TRY=16,**cfg)
    add(f'guide{k}',H2_TRUST=k,H2_TRAN_TRY=16,guide=1,**cfg)
   add('cold',pred=0,H2_SHADOW=1,H2_EXACT=1,H2_VERIFY=3)
  elif mode=='strictlimit':
   for k in (0,10,12,16,20,32):
    add('cold'+str(k),pred=0,H2_SHADOW=1,H2_VERIFY=3,H2_TRAN_TRY=k)
   add('warm',H2_SHADOW=1,H2_VERIFY=3,H2_TRAN_TRY=16)
   add('pred',H2_SHADOW=1,H2_VERIFY=3,H2_TRAN_TRY=16,guide=1)
  elif mode=='timeline':
   add('native',vec=0,pred=0,H2_VERIFY=3,H2_STEPS=1)
   add('fast',H2_SHADOW=1,H2_VERIFY=3,H2_STEPS=1,H2_HOMOTOPY=12,H2_SEED=101)
   add('pred',H2_SHADOW=1,H2_VERIFY=3,H2_STEPS=1,H2_HOMOTOPY=12,H2_SEED=101,guide=1)
   add('warm',vec=0,H2_VERIFY=3,H2_STEPS=1)
  elif mode=='limit':
   for k in (0,12,18,24,32,48,64):
    for g in (0,1):
     add(f'cap{k}_p{g}',H2_SHADOW=1,H2_VERIFY=3,H2_HOMOTOPY=12,H2_SEED=101,guide=g,H2_TRAN_TRY=k)
  elif mode=='ground':
   for k in [0,1,2,3]:
    add('ground'+str(k),H2_SHADOW=1,H2_VERIFY=3,H2_GROUND=k)
  elif mode=='lower':
   add('base',path='hvec',H2_VERIFY=3)
   add('eager',H2_VERIFY=3)
   add('lazy',H2_SHADOW=1,H2_VERIFY=3)
   add('seed',H2_SHADOW=1,H2_VERIFY=3,H2_HOMOTOPY=12,H2_SEED=101)
   add('predict',H2_SHADOW=1,H2_VERIFY=3,H2_HOMOTOPY=12,H2_SEED=101,guide=1)
   add('smooth',H2_SHADOW=1,H2_VERIFY=3,H2_HOMOTOPY=12,H2_SEED=101,guide=.25)
  elif mode=='exact':
   add('base',path='hexact',pred=0,H2_VERIFY=3)
   add('cold',pred=0,H2_SHADOW=1,H2_VERIFY=3)
   add('fresh',pred=0,H2_SHADOW=1,H2_VERIFY=0)
   add('warm',H2_SHADOW=1,H2_VERIFY=3)
   add('direct',H2_SHADOW=1,H2_VERIFY=3,H2_HOMOTOPY=12,H2_SEED=101)
  elif mode=='facts':
   add('facts',H2_VERIFY=3,H2_FACTS=1)
  elif mode=='audit':
   add('cold',pred=0,H2_DC_TRACE=1,H2_VERIFY=1)
   add('warm',H2_VERIFY=1)
   add('forecast',guide=1,H2_VERIFY=1)
   for depth in (1,2,3,5,7,8):
    add('polish'+str(depth),H2_POLISH=depth,H2_VERIFY=1)
  elif mode=='boot':
   for limit in [0,4,6,8,10,12,16,24,30]:
    add('seed'+str(limit),n=1,H2_DC_TRACE=1,H2_SEED=limit,H2_VERIFY=1)
  elif mode=='steps':
   for k in [0,9,10,12,14,16,20,24,32,48,64]:
    add('lim'+str(k),n=1,H2_DC_TRACE=1,H2_SEED=101,H2_HOMOTOPY=k,H2_VERIFY=1)
  elif mode=='span':
   for k in [0,9,10,12,16,24,32,64,96]:
    add('cold'+str(k),pred=0,H2_HOMOTOPY=k,H2_VERIFY=3)
   add('base',vec=0,pred=0,H2_VERIFY=3)
  elif mode=='point':
   add('cold',pred=0,H2_VERIFY=1)
   add('warm',H2_VERIFY=1)
   add('filtered',H2_VERIFY=3)
   add('guided',guide=1,H2_VERIFY=3)
  elif mode=='pair':
   add('cold',pred=0)
   add('warm')
   add('guided',guide=1)
   add('dc',H2_VERIFY=2)
  else:raise ValueError(mode)
  rng.shuffle(jobs);result.extend(jobs)
 return result
def main():
 d,v,mode,reps=sys.argv[1:5]
 fast.test();fast.patch()
 h.c.run=h.batch;h.c.run_trials(d,tests(v,mode,int(reps)))
if __name__=='__main__':main()
