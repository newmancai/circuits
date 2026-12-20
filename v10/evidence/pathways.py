"""Review original NIiter trajectories. Analyze recurrence; never skip a solve."""
from task2 import *
def tracks(z):
 rows=[];gcounts=collections.Counter();h=collections.Counter();tally=0
 for p in z:
  if '--pathlog/'not in p.name or not re.match(r'test_\d+.log$',P(p.name).name):continue
  case=int(P(p.name).stem[5:])
  l=z.extractfile(p).read().decode(errors='ignore')
  calls=collections.defaultdict(list)
  marks={}
  for line in l.splitlines():
   if line.startswith('NEWTON '):
    parts=line.split();v=list(map(float,parts[1:]))
    call=int(v[0]);assert v[1]==len(calls[call])
    calls[call].append(v)
   if line.startswith('H2OP gmin='):
    fields=dict(s.split('=')for s in line.split()[1:])
    assert int(fields['iter'])==len(calls[call])
    marks[call]=int(fields['conv'])
  for j,x in calls.items():
   r=np.asarray(x)
   row=dict(case=case,call=j,gmin=x[0][2],physical=x[0][3],iter=len(x),phase='direct' if j==1 else 'dynamic'if j in marks else 'other',status=marks.get(j,-1))
   for key,i in [('rhs',5),('state',6),('full',7)]:
    hits=np.flatnonzero(r[:,i])
    row[key+'_first']=int(hits[0])if len(hits)else -1
    row[key+'_saved']=len(x)-1-int(hits[0])if len(hits) else 0
   if len(x)>1:
    row['period_min']=np.min(r[1:,11])
    row['last_dist']=r[-1,11]
    row['last_period']=int(r[-1,10])
   rows.append(row)
  tally+=1
 assert tally==100
 return sorted(rows,key=lambda r:(r['case'],r['call']))
def main(q):
 rows=[]
 for n in nodes:
  with tarfile.open(n+'-'+q+'.tgz')as z:r=tracks(z)
  if rows:assert r==rows
  else:rows=r
 out('dc_paths',rows)
 states={r['phase']for r in rows}
 summary=[]
 for mode in ['direct','dynamic','other','any']:
  for valid in ('all','timeout','short'):
   group=[r for r in rows if (mode=='any'or r['phase']==mode)and(valid=='all'or (r['iter']==101)==(valid=='timeout'))]
   if not group:continue
   x=dict(phase=mode,length=valid,calls=len(group),iters=sum(r['iter']for r in group),fail101=sum(r['iter']==101 for r in group))
   for key in ['rhs','state','full']:
    hits=[r for r in group if r[key+'_first']>=0]
    x[key+'_recurrent']=len(hits);x[key+'_potential']=sum(r[key+'_saved']for r in hits)
   summary.append(x)
 out('dc_stats',summary)
if __name__=='__main__':main(*sys.argv[1:])
