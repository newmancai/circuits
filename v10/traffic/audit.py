"""Recompute chronological, stock, CPU and queue checks from raw traffic logs."""
from pathlib import Path as P
import sys,tarfile,json,statistics as st,collections
sys.path.insert(0,str(P('fieldlab').resolve()))
from audit import check,audit,effects
modes={'tgroups':('groups',lambda j:j//25*50),'ttrain':('train',lambda j:j//10*19),
       'tburst':('burst',lambda j:j//20*65),'tstagger':('stagger',lambda j:j*2.5)}
def main(*tags,delay=False):
 extra=[];contrasts=[];summary=[]
 for tag in tags or [('age'+s[1:] if delay else s)for s in modes]:
  name,release=modes['t'+tag[3:]if tag.startswith('age')else tag]
  label='ng_'+tag
  rows=check(tag,label)
  assert all(x['native_exact']==x['official']=='100'for x in rows)
  for h in audit.nodes:
   records=collections.defaultdict(dict)
   with tarfile.open(f'{h}-{tag}.tgz','r|gz')as f:
    for e in f:
     d,_,leaf=e.name.rpartition('/')
     if leaf in ('master.log','schedule.json','result.json','release.ns'):
      records[d][leaf]=f.extractfile(e).read()
   for d,rec in records.items():
    if 'result.json'not in rec:continue
    obj=json.loads(rec['result.json']);k=P(d).name.split('--')[-1]
    assert obj['timing']==name and obj['cores']==list(range(80,96))
    if k!='stock':
     assert [int(t)for t in rec['release.ns'].split()]==[int(release(j)*1.e6)for j in range(100)]
    a=obj['runs']
    assert len(a)==100
    for j,x in enumerate(a):
     assert x['idx']==j+1 and x['arrival_ms']==release(j) and x['start_ms']>=release(j)
     assert 0<=x['queue_ms']<=x['response_ms'] and x['end_ms']<=obj['full_ms']
     assert abs(x['queue_ms']+release(j)-x['start_ms'])<1.e-7 and abs(x['response_ms']+release(j)-x['end_ms'])<1.e-7
     if k in ('pin','stripe'):assert j%16==x['slot']
     if x.get('share_clone'):
      parent=int(x['share_parent'])-1
      assert 0<=parent<j and a[parent]['start_ms']>=release(j) and (k in ('join','adapt')or k.endswith('DC'))
    log={}
    if k not in ('stock','stripe','kf','pin'):
     log=json.loads(rec['schedule.json'])
     line,=[x for x in rec['master.log'].decode(errors='replace').splitlines()if x.startswith('SCHEDULE ')]
     assert log=={f:int(v)for f,v in [x.split('=')for x in line.split()[1:]]}
     assert 1<=log['peak']<=16 and log['rows']==100 and 0<log['spent_ns']<=16*log['interval_ns']
     assert log['pairs']==sum(q.get('share_clone',0)for q in a)and log['cuts']==sum(q.get('schedule_cuts',0)for q in a)
     if k in ('queue','join'):assert log['cuts']==0
     if delay:
      pace=int(obj['extra'].get('H2_PACE',0))
      assert 0<=log['pressure']<=log['early']<=log['cuts']
      if not pace:assert log['early']==0
      else:assert k.removesuffix('DC')==('age','credit','bound','hybrid')[pace-1]
    last=release(99)
    extra.append(dict(tag=tag,host=h,trial=P(d).name,experiment=k,full_ms=obj['full_ms'],last_release_ms=last,
        drain_ms=obj['full_ms']-last,shutdown_ms=obj['teardown_ms'],before_last=sum(x['end_ms']<last for x in a),
        after_last_started=sum(x['start_ms']>=last for x in a),max_response=max(x['response_ms']for x in a),
        p99_response=sorted(x['response_ms']for x in a)[98],p99_queue=sorted(x['queue_ms']for x in a)[98],
        pairs=log.get('pairs',0),cuts=log.get('cuts',0),peak=log.get('peak',''),early=log.get('early',0),pressure=log.get('pressure',0)))
  metrics=audit.readcsv(label+'_summary')
  for item in metrics:
   vals=[q for q in extra if q['experiment']==item['experiment']and q['tag']==tag]
   assert len(vals)==int(item['reps'])
   for k in list(vals[0])[5:]:
    item[k]=st.median(x[k]for x in vals)if vals[0][k]!=''else ''
   summary.append(item)
  pairs=[('stripe','kf'),('pin','queue'),('queue','cut'),('queue','join'),('cut','adapt'),('pin','adapt'),('kf','adapt')]
  if delay:
   pairs=[('pin','queue'),('queue','cut'),('cut','adapt')]+[(ref,t+s)for t in ('age','credit','bound','hybrid')for ref,s in [('cut',''),('adapt','DC'),('queue','DC'),('pin','DC')]]
  contrasts+=list(effects.effects(label,pairs))
 if not tags:
  p='latency' if delay else 'traffic'
  audit.out(p+'_extra',extra);audit.out(p+'_summary',summary);audit.out(p+'_effects',contrasts)
 print(len(extra),'temporal audits')
if __name__=='__main__':
 if sys.argv[1:2]==['delay']:main(*sys.argv[2:],delay=True)
 else:main(*sys.argv[1:])
