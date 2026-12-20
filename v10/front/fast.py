"""Equivalent table lowering with one whitelist check for all numeric values."""
import sys,os,re,hashlib,random
from pathlib import Path as P
import run as h
import plan
from expand import read_table
original=read_table
s=P('sweep/expand.py').read_text().split('def instantiate(')[0]
old="assert all(re.fullmatch(r'[-+.0-9eE]+',x) for r in rows for x in r)"
assert s.count(old)==1
s=s.replace(old,"assert not re.search(r'[^-+.0-9eE ]',' '.join(' '.join(r) for r in rows))")
exec(s)
def patch():
 plan.read_table=read_table
def test():
 import tempfile
 root=P('publicsrc/task2')
 for n in (8,16,100):
  z=(root/f'public{n:02d}.sp').read_bytes()
  assert original(z)==read_table(z)
 with tempfile.TemporaryDirectory()as q:
  f=P(q)
  plan.read_table=original
  plan.prepare(root,f);base={k.name:k.read_bytes()for k in f.iterdir()}
  patch();plan.prepare(root,f)
  assert base=={k.name:k.read_bytes()for k in f.iterdir()}
def trials(path,v,mode,count=3):
 rng=random.Random(758)
 l=[]
 def add(name,layout=0,scale=1,**kw):
  cfg=dict(H2_VECTOR='2',H2_BEGIN='2',H2_ONE='1',H2_PREDICT='anchor',H2_DC_MODEL='1')
  if scale:cfg.update(H2_TRANSFER=str(scale),H2_LAYOUT=str(layout))
  cfg.update(kw)
  l.append((name,dict(n=100,clients=16,binpath=v+'/client',extra=cfg)))
 for i in range(count):
  samples=[]
  if mode=='short':
   add('warm',scale=0)
   add('all');add('nine',9);add('three',3)
   add('small',3,.5);add('large',3,1.25)
  else:raise ValueError(mode)
  rng.shuffle(l if not i else samples)
  if i:
   size=len(l)//(i+1);part=l[-size:];rng.shuffle(part);l[-size:]=part
 patch()
 h.c.run=h.batch
 h.c.run_trials(path,l)
if __name__=='__main__':
 test()
 trials(*sys.argv[1:4],int(sys.argv[4]))
