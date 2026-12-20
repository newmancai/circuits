"""Numerical equivalence modes. Keep cold reference solve and strict
IEEE math in the exact path. No access to official or baseline output."""
import sys,random
from pathlib import Path as P
import run as h
mode=sys.argv[2];v=sys.argv[3]
jobs=[];rng=random.Random(274)
def add(name,folder=v,vec=2,one=1,pred=1,guide=None,clients=16,n=100,**p):
 env=dict(H2_VECTOR=str(vec),H2_ONE=str(one),H2_BEGIN='2',**p)
 if pred:env['H2_PREDICT']='anchor'
 if guide is not None:env['H2_TRANSFER']=str(guide)
 jobs.append((name,dict(clients=clients,n=n,binpath=folder+'/client',extra=env)))
if mode=='strict':
 for rep in range(5):
  tests=list('abcdef')
  rng.shuffle(tests)
  for k in tests:
   if k=='a':add('cold',pred=0)
   if k=='b':add('warm',pred=1)
   if k=='c':add('prior',vec=0,pred=0)
   if k=='d':add('forecast',pred=1,guide=1)
   if k=='e':add('fastcold','fsnap1',pred=0)
   if k=='f':add('fast','fsnap1',pred=1,guide=1)
elif mode=='boot':
 for k in range(3):
  add('boot',pred=0,H2_DC_MODEL='1')
  add('bootwarm',H2_DC_MODEL='1')
  add('bootguide',H2_DC_MODEL='1',guide=1)
  add('pure',pred=0)
  add('warm')
elif mode=='dc':
 for name,opt in [('base',''),('direct','noopiter'),('short','itl1=20'),('veryshort','itl1=8'),
        ('gm2','noopiter gminsteps=2'),('gm6','noopiter gminsteps=6'),('gm12','noopiter gminsteps=12')]:
  jobs.append((name,dict(backend='stats',clients=16,n=100,binpath='vmos6/client',extra={},opts=opt)))
else:raise ValueError(mode)
h.c.run=h.batch
h.c.run_trials(sys.argv[1],jobs)
