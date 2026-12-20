"""Recompute inputs, outputs and paired contrasts from the returned experiments.
Run from the release tree containing the original input and the raw .tgz files.
The first stock execution is an independent reference, and every separate
stock run is required to be byte-identical on both hosts."""
from pathlib import Path as P
import sys,tarfile,collections,json,csv,itertools,math,statistics as st
sys.path.insert(0,str(P('evidence').resolve()))
import task2 as audit,effects
from waves import text
import numpy as np
def ownref(tag):
 data={}
 for h in audit.nodes:
  with tarfile.open(f'{h}-{tag}.tgz','r|gz')as f:
   for e in f:
    if '--stock/'not in e.name or not e.name.endswith('_tran.out'):continue
    k=P(e.name).name
    b=f.extractfile(e).read()
    assert data.setdefault(k,b)==b
 assert len(data)==100
 return {j:(audit.sha(data[k]),np.array(text(data[k])),np.array(text((audit.root/'golden'/k).read_bytes())))for j in range(1,101)for k in [audit.rkey(j)]}
def check(tag,label):
 # Reuse the main comparison with independent stock files in this experiment.
 ref=ownref(tag)
 prior=audit.load_refs
 try:
  audit.load_refs=lambda:ref
  audit.batch([tag],label)
 finally:audit.load_refs=prior
 return audit.readcsv(label+'_runs')
def expr():
 tag='exprmain'
 rows=check(tag,'ng_expr')
 assert all(r['native_exact']=='100' and r['official']=='100'and int(r['retried'])==0 for r in rows)
 trace=[]
 for h in audit.nodes:
  with tarfile.open(f'{h}-{tag}.tgz','r|gz')as z:
   for f in z:
    if not f.name.endswith('/result.json'):continue
    trial=P(f.name).parent.name
    x=json.loads(z.extractfile(f).read())
    k=trial.split('--')[-1]
    if k not in ('fold','inline','cache','snapFold','snapCache','snapInline'):continue
    r=x['runs']
    # Forked checkpoint children inherit counters. Preparation ran once in the parent.
    admissions=[q for q in r if not q.get('share_clone')]
    assert len(admissions)==(94 if k.startswith('snap')else 100)
    def total(name):return sum(int(q.get(name,0))for q in admissions)
    a,b,c,d=[total(k)for k in ('share_models','share_fhit','share_fmiss','share_fbusy')]
    assert a==46*len(admissions)and a==b+c
    if k.lower().endswith('cache'):assert c>=282 and b>0
    else:assert b==0
    assert all(q['checked_points']==q['points'] and q['accepted_eta']<=1.e-10 for q in r)
    trace.append(dict(host=h,trial=trial,experiment=k,physical_preparations=a,actual_hit=b,actual_miss=c,collision=d,rate=b/a))
 audit.out('field_physical',trace)
 tests='kf/fold,fold/cache,kf/flags,kf/inline,flags/inline,snapshot/snapFold,snapFold/snapCache,snapshot/snapInline,snapFold/snapInline,inline/snapInline,stock/snapInline,kf/snapInline'
 e=list(effects.effects('ng_expr',[tuple(t.split('/'))for t in tests.split(',')]))
 audit.out('field_effects',e)
 print('verified',len(rows),'batches and',len(trace),'physical ledgers')
if __name__=='__main__':expr()
