"""Unscored: report every row of a stress table that stock NG failed to finish.
All row identities retained. A failed stock case cannot count as a pass.
"""
import sys,os,json,re,hashlib
from pathlib import Path as P
sys.path.insert(0,str(P('front').resolve()))
import run as h,plan
from waves import metrics
def main(inputdir,dest):
 origin=P(inputdir);d=P(dest);d.mkdir()
 assert not (origin/'000--baseline/result.json').exists()
 root=origin/'table'
 cases=json.loads((origin/'jobs.json').read_text())
 meta=json.loads((origin/'derived.json').read_text())
 assert h.sha(root/'public100.sp')==meta['input_sha']
 stock=origin/'000--baseline'
 key=lambda i:f'test_{i:03d}_tran.out'
 active=[i for i in range(1,101) if (stock/key(i)).exists()]
 bad=[i for i in range(1,101) if i not in active]
 assert active and bad
 for i in bad:
  log=(stock/f'test_{i:03d}.log').read_text(errors='replace')
  assert 'aborted'in log
 print('Successful stock',len(active),'unsolved',bad,flush=True)
 old=plan.read_table
 def plan_for(src):
  a,p,v,z=old(src)
  return a,p,[v[i-1]for i in order],z
 plan.read_table=plan_for
 report=dict(meta=meta,completed=active,unsolved=bad,candidates={},failed_attempts={})
 for part,order,n in [('paired',active+bad,len(active)),('unpaired',bad+active,len(bad))]:
  for method,options in cases[1:]:
   if part=='unpaired' and method not in ('kf','branch19'):continue
   out=d/(part+'--'+method)
   try:
    r=h.batch(out,n=n,clients=min(16,n),root=root,**options)
   except RuntimeError as e:
    if part=='paired':raise
    report['failed_attempts'][method]=str(e)[:600];continue
   if part=='unpaired':
    report['failed_attempts'][method]='finished_without_reference';continue
   records=[]
   for j,idx in enumerate(active,1):
    ref=(stock/key(idx)).read_bytes();b=(out/key(j)).read_bytes()
    t=metrics(ref,b);x=r['runs'][j-1]
    assert x['checked_points']==x['points'] and x['no_solve']==0 and x['accepted_eta']<=1.e-10
    records.append(dict(idx=idx,job=j,hash=h.sha(out/key(j)),reference=h.sha(stock/key(idx)),exact=ref==b,**t))
   print(method,sum(x['exact']for x in records),max(x['mae']for x in records),flush=True)
   report['candidates'][method]=records
 (d/'supplement.json').write_text(json.dumps(report))
 print('FINISHED',flush=True)
if __name__=='__main__':main(*sys.argv[1:])
