"""Check dispatch timestamps and summarize native vs synthetic arrivals."""
from pathlib import Path as P
import sys,tarfile,json,collections,csv,statistics as st
sys.path.insert(0,str(P('fieldlab').resolve()))
from audit import check,audit,effects
import numpy as np
modes={'arrive400':('waves',lambda j:j//20*400),'arrive65':('burst',lambda j:j//20*65),'arrive25':('stagger',lambda j:j*2.5)}
def main(*tags):
 extra=[];contrasts=[];summary=[]
 for tag in tags or modes:
  name,release=modes[tag]
  label='ng_'+tag
  rows=check(tag,label)
  assert all(x['native_exact']=='100'for x in rows if x['experiment']in ('kf','stock','stripe'))
  for h in audit.nodes:
   with tarfile.open(f'{h}-{tag}.tgz','r|gz')as f:
    for e in f:
     if e.name.endswith('/release.ns'):
      assert [int(t)for t in f.extractfile(e).read().split()]==[int(release(j)*1.e6)for j in range(100)]
     if not e.name.endswith('/result.json'):continue
     d=json.loads(f.extractfile(e).read())
     assert d['timing']==name and d['cores']==list(range(32,48))
     a=d['runs'];k=P(e.name).parent.name.split('--')[-1]
     for j,x in enumerate(a):
      assert x['arrival_ms']==release(j) and x['start_ms']>=release(j)
      assert 0<=x['queue_ms']<=x['response_ms']
      assert abs(x['queue_ms']+release(j)-x['start_ms'])<1.e-7 and abs(x['response_ms']+release(j)-x['end_ms'])<1.e-7
      if k=='stripe':assert j%16==x['slot']
     last=release(99)
     extra.append(dict(tag=tag,host=h,trial=P(e.name).parent.name,experiment=k,
        full_ms=d['full_ms'],last_release_ms=last,drain_ms=d['full_ms']-last,shutdown_ms=d['teardown_ms'],before_last=sum(x['end_ms']<last for x in a),
        after_last_started=sum(x['start_ms']>=last for x in a),max_response=max(x['response_ms']for x in a)))
  metrics=audit.readcsv(label+'_summary')
  for item in metrics:
   vals=[q for q in extra if q['experiment']==item['experiment']and q['tag']==tag]
   assert len(vals)==int(item['reps'])
   for k in ('last_release_ms','drain_ms','before_last','after_last_started','max_response'):
    item[k]=st.median(x[k]for x in vals)
   summary.append(item)
  pairs=[('stripe','kf'),('stock','kf')]
  if any(q['experiment']=='wire1'for q in metrics):
   pairs+= [('local','wire1'),('kf','wire1')]+[(f'fixed{g}',f'wire{g}') for g in (2,4,8)]
  contrasts+=list(effects.effects(label,pairs))
 audit.out('arrival_extra',extra);audit.out('arrival_summary',summary);audit.out('arrival_effects',contrasts)
 print(len(extra),'temporal audits')
if __name__=='__main__':main(*sys.argv[1:])
