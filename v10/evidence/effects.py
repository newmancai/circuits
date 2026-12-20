"""Paired within-node contrasts for randomized complete blocks.
Percentile intervals describe existing hosts and repeated timings only."""
from pathlib import Path as P
import csv,collections as co,sys,math,statistics as st,random
def read(label):return list(csv.DictReader(P('proof',label+'_runs.csv').open(encoding='utf8')))
def write(path,r):
 with P('proof',path+'.csv').open('w',encoding='utf8',newline='')as f:
  w=csv.DictWriter(f,fieldnames=list(r[0]));w.writeheader();w.writerows(r)
def blocks(label):
 a=read(label)
 k={x['experiment']for x in a}
 b={}
 for host in sorted({x['host']for x in a}):
  jobs=sorted((x for x in a if x['host']==host),key=lambda q:q['trial'])
  ids=[int(x['trial'].split('--')[0])for x in jobs]
  assert (not len(ids)%len(k))and ids==list(range(ids[0],ids[0]+len(ids)))
  parts=[]
  for n in range(0,len(jobs),len(k)):
   row={x['experiment']:float(x['full_ms'])for x in jobs[n:n+len(k)]}
   assert set(row)==k
   parts.append(row)
  b[host]=parts
 assert sorted(b)==['g0010','g0011']
 assert len(b['g0010'])==len(b['g0011'])
 return b
def effects(label,tests,rep=12000):
 b=blocks(label);hosts=sorted(b)
 for base,trial in tests:
  v=[(x[base],x[trial])for h in hosts for x in b[h]]
  saves=[u-t for u,t in v]
  ratios=[u/t for u,t in v]
  generator=random.Random(3749)
  n=len(b[hosts[0]])
  medians=[]
  for _ in range(rep):
   ids=[j*n+generator.randrange(n)for j in range(len(hosts))for i in range(n)]
   medians.append(st.median(saves[i]for i in ids))
  medians.sort()
  yield dict(test=label,reference=base,candidate=trial,paired_blocks=len(v),wins=sum(x>0 for x in saves),
         median_delta_ms=st.median(saves),p025_ms=medians[rep//40],p975_ms=medians[-1-rep//40],
         median_ratio=st.median(ratios),min_delta_ms=min(saves),max_delta_ms=max(saves),
         median_g0010=st.median(saves[:n]),median_g0011=st.median(saves[n:]))
def main():
 jobs={'ng_late':[('stock','kf'),('share','kf'),('strict','kf'),('kf','branch19'),('branch17','branch19'),('branch20','branch19')],
       'ng_fresh':[('stock','kf'),('share','kf')],
       'ng_mixcpu':[('local','m1w8'),('m0w4','m1w4'),('m0w4','m2w4'),('m2w4','m2wait')],
       'ng_mixgpu':[('single','gpu1s1'),('gpu1s1','gpu1s2')]+[(f'fixed{n}',f'gpu{n}s1')for n in (2,4,8)],
       'ng_fleet':[(f'base{n}',f'carry{n}')for n in (1,2,4,8)]+[('both1','duo1')]}
 if P('proof/ng_wire_runs.csv').exists():
  jobs['ng_wire']=[(f'plain{n}',f'wire{n}')for n in (1,2,4,8)]+[(f'fixed{n}',f'wire{n}') for n in (2,4,8)]+[(f'wire{n}',f'stick{n}')for n in (2,4,8)]
 if P('proof/ng_snap_runs.csv').exists():
  jobs['ng_snap']=[('stripe','kf'),('kf','snapshot'),('together','snapshot'),('kf','together'),('kf','priority')]
 for p in sys.argv[1:]:
  title,contrasts=p.split('=')
  jobs[title]=[tuple(x.split('/'))for x in contrasts.split(',')]
 data=[x for j,tests in jobs.items()for x in effects(j,tests)]
 write('paired_effects',data)
 print(len(data),'paired contrasts')
if __name__=='__main__':main()
