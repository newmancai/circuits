"""Validate numeric outputs, physical slot budget and queueing for the lab."""
from pathlib import Path as P
import tarfile,collections,json,csv,re,sys,statistics as st,importlib.util
sys.path.insert(0,str(P('fieldlab').resolve()))
from audit import check,audit,effects
jobs={
'ng_widthverify':('wconfirm','Qtail15pDC/Rtail15pDC,Rtail15pDC/Ttail15pDC,tail15pDC/Ttail15pDC,Rtail15pDC/tail15pDC'),
'ng_widthtest':('wtrial','Qtail15pDC/Rtail15pDC,Rtail15pDC/Ttail15pDC,tail15pDC/Ttail15pDC,Rtail15pDC/tail15pDC'),
'ng_final':('frozen','stock/tail15pDC,share/tail15pDC,kf/tail15pDC,snapshot/tail15pDC,HDC/flowDC,flowDC/tailDC,tail/tailDC,flow15pDC/tail15pDC,tail15p/tail15pDC,tailDC/tail15pDC,tail15pDC/tail15pDCcheck'),
'ng_ablated':('ablated','tail0sDC/tail1sDC,tail0sDC/tail2sDC,tail0sDC/tail4sDC,tail0sDC/tail7sDC,tail7pDC/tail15pDC,tailDC/JtailDC,tailDC/tail15pDC,tail15pDC/Ptail15pDC'),
'ng_pairs':('pair1','tailDC/tail15pDC,tail7pDC/tail15pDC'),
'ng_polar':('ppilot1','tailDC/tail15pDC,tail15pDC/Ptail15pDC'),
'ng_widthpilot':('jpilot','HDC/JDC,tailDC/JtailDC,JtailDC/JtailDCcheck'),
'ng_statepilot':('nstudy','tailDC/tail0sDC,tail0sDC/tail1sDC,tail0sDC/tail2sDC,tail0sDC/tail4sDC,tail0sDC/tail7sDC,tailDC/tail7sDC'),
'ng_vecmath':('vmath','K/E,K/F,E/F,KDC/EDC,EDC/FDC,KDC/FDC,F/FDC,kf/FDC,stock/FDC'),
'ng_lanereal':('packreal','G/Gmask,G/Gcalls,GDC/GDCmask,GDC/GDCcalls,FDC/GDCmask,GDCshuffle/GDCmask,Gshuffle/Gmask'),
'ng_phase':('phasemain','HDC/flowDC,flowDC/splitDC,flowDC/tailDC,flowDC/tail16DC,flowDC/tail32DC,flowDC/time3DC,flowDC/time6DC,tail16DC/oldestDC,tail16DC/time3DC,splitDC/sliceDC,FDC/time3DC')
}
def journal(tag,host):
 records=collections.defaultdict(dict)
 with tarfile.open(f'{host}-{tag}.tgz','r|gz')as z:
  for m in z:
   d,_,f=m.name.rpartition('/')
   if f in ('master.log','result.json','schedule.json'):
    records[d][f]=z.extractfile(m).read()
 result=[]
 for d,rec in records.items():
  a=json.loads(rec['result.json'])
  name=P(d).name;k=name.split('--')[-1]
  cfg=a.get('extra',{})or {}
  if not cfg.get('H2_STAGE_FIFO'):continue
  line,=[x for x in rec['master.log'].decode(errors='replace').splitlines()if x.startswith('SCHEDULE ')]
  log={f:int(v)for f,v in [x.split('=')for x in line.split()[1:]]}
  assert log==json.loads(rec['schedule.json'])
  r=a['runs'];last=max(x['child_done_ms']for x in r)
  assert log['peak']==len(a['cores'])==16 and log['rows']==len(r)==100
  assert log['cuts']==sum(q.get('schedule_cuts',0)for q in r)
  active=log['spent_ns']*1e-6/16
  runtime=log['interval_ns']*1e-6
  assert 0<active<=runtime
  # interval starts before the first dispatch. A host can be descheduled
  # during that gap. It may not understate the observed child lifetimes.
  assert last-a['parsed_ms']<=runtime+1e-4 and runtime<=a['full_ms']+1e-4
  wait=sum(x.get('schedule_wait_us',0)for x in r)*.001/16
  tracked=sum(x['ng_ms']for x in r if not x.get('share_clone'))/16
  stats=dict(tag=tag,host=host,trial=name,experiment=k,
        full_ms=a['full_ms'],first_ms=a['parsed_ms'],interval_ms=runtime,allocated_ms=active,
        gap_ms=runtime-active,pause_ms=wait,child_wall_eq_ms=tracked,output_ms=a['full_ms']-last,
        slot_util=active/runtime,peak=log['peak'],active_and_stopped=log['alive'],cuts=log['cuts'],
        p99_response=sorted(x['response_ms']for x in r)[98],
        prep_queue_ms=st.median(x['queue_ms']for x in r),resumed=sum(q.get('schedule_cuts',0)>0 for q in r))
  result.append(stats)
 return result
def main(*keys):
 contrasts=[];records=[]
 for label in keys or jobs:
  tag,tests=jobs[label]
  ledger=check(tag,label)
  for r in ledger:
   if r['experiment']=='share':
    assert r['official']=='100'
    continue
   assert r['native_exact']==r['native_lt_1mv']==r['native_uniform_lt_1mv']==r['official']=='100'
   if r['experiment']=='stock':continue
   assert int(float(r['checked_points']))==int(float(r['points']))==14050
   assert int(float(r['retried']))==0
  if any('H2_STAGE_FIFO'in x['flags']for x in ledger):
   for h in audit.nodes:records+=journal(tag,h)
  if tests:contrasts+=list(effects.effects(label,[tuple(k.split('/'))for k in tests.split(',')]))
 summary=[]
 for exp in sorted(set((x['tag'],x['experiment'])for x in records)):
  a=[x for x in records if (x['tag'],x['experiment'])==exp]
  q=dict(tag=exp[0],experiment=exp[1],reps=len(a))
  for k in list(a[0])[4:]:q[k]=st.median(x[k]for x in a)
  summary.append(q)
 if not keys:
  audit.out('stage_effects',contrasts);audit.out('stage_runs',records);audit.out('stage_summary',summary)
 for q in summary:print(q['experiment'],*[round(q[k],2)for k in ('full_ms','gap_ms','allocated_ms','cuts','active_and_stopped')])
if __name__=='__main__':main(*sys.argv[1:])
