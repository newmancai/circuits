"""Consistency checks for the public tables using only the standard library.
Run in the kit root. This verifies archived summaries, not a new hardware run."""
import collections as co,csv,hashlib,math,statistics as st,sys
from pathlib import Path as P
if not __debug__:raise RuntimeError('Run without -O')
def rows(f):return list(csv.DictReader(P('proof',f+'.csv').open(encoding='utf8')))
def inputs():
 for stage,expected in [('task1',33),('task2',107)]:
  d=P('publicsrc',stage)
  pairs=[x.split(None,1)for x in (d/'SHA256SUMS').read_text().splitlines()if x.strip()]
  assert len(pairs)==len(set(x[1]for x in pairs))==expected
  for key,f in pairs:
   assert not P(f).is_absolute()and'..'not in P(f).parts
   assert key==hashlib.sha256((d/f).read_bytes()).hexdigest(),f
  print(stage,expected,'inputs OK')
def lu():
 p=[x for x in rows('release_process')if x['tag']=='release9']
 assert len(p)==612 and {x['host'] for x in p}=={'g0010','g0011'}
 bins=co.defaultdict(list)
 for x in p:
  assert x['valid']=='1' and x['cpus']=='16' and int(x['rc'])==0
  assert float(x['rel2'])<=1e-6 and float(x['eta'])<=1e-10
  bins[x['case'],x['method'],int(x['cards'])].append(x)
 table=rows('release9')
 assert len(table)==9
 gm=[]
 for x in table:
  keys={'lu'+str(n):('lu',n)for n in (1,2,4,8)}
  keys.update({k+'1':(k,1) for k in ['cu','p','graph']})
  keys.update({'mg'+str(n):('mg',n)for n in (2,4,8)})
  for step,(method,n)in keys.items():
   group=bins[x['case'],method,n]
   assert co.Counter(z['host']for z in group)=={'g0010':3,'g0011':3}
   for col in ['io','first','proxy','resident']:
    v=st.median(float(z[col])for z in group)
    assert math.isclose(v,float(x[step+'_'+col]),abs_tol=1e-6),(step,x['case'],col,v,x[step+'_'+col])
  for col in ['io','proxy','resident']:
   for kind,ours in [('our',True),('dss',False)]:
    v=min(float(x[key+'_'+col]) for key in keys if key.startswith('lu')==ours)
    assert math.isclose(v,float(x[kind+'_best_'+col]),abs_tol=1e-6)
  gm.append(float(x['dss_best_io'])/float(x['lu1_io']))
 multi=[x for x in rows('release_plan')if int(x['cards'])>1]
 assert len(multi)==162 and all(x['active']==x['cards'] and int(x['branch_probe_fallback'])==0 for x in multi)
 print('Public9',len(p),'processes,',len(multi),'cooperative LU checks, single GPU faster on',sum(v>1 for v in gm),'GM %.4fx'%st.geometric_mean(gm))
def sweep(label='ng_late'):
 batches=rows(label+'_runs')
 for y in rows(label+'_summary'):
  jobs=[x for x in batches if x['experiment']==y['experiment']and x['tag']==y['tag']]
  assert len(jobs)==int(float(y['reps']))
  assert set(x['host']for x in jobs)=={'g0010','g0011'}
  assert math.isclose(st.median(float(x['full_ms']) for x in jobs),float(y['full_ms']),abs_tol=1e-6)
  for key in 'official native_lt_1mv native_uniform_lt_1mv native_exact archive_lt_1mv archive_uniform_lt_1mv'.split():
   assert min(float(x[key])for x in jobs)==float(y[key]),(label,key)
  if y['experiment'] in ('kf','snapshot','snapshotCheck','priority','together','stripe'):
   assert all(int(x['native_exact'])==int(x['official'])==int(x['n'])==100 for x in jobs)
   assert all(float(x['points'])==float(x['checked_points'])and float(x['accepted_eta'])<1.e-10 for x in jobs)
   if y['experiment'] in ('snapshot','snapshotCheck'):
    assert all(float(x['share_emitted'])==float(x['share_clone'])==6 and not float(x.get('share_cold')or 0) for x in jobs)
 print(label,len(batches),'batch records OK')
def paired():
 samples=rows('ng_late_samples')
 for h in ('g0010','g0011'):
  ref={x['idx']:x['sha']for x in samples if x['host']==h and x['experiment']=='stock'}
  kf={x['idx']:x['sha']for x in samples if x['host']==h and x['experiment']=='kf'}
  assert len(ref)==100 and ref==kf
  for m in ('kf','branch19'):
   a=[x for x in rows('ng_blind_runs')if x['method']==m and x['host']==h and x['kind']=='local']
   b=[x for x in rows('ng_blind_recovered')if x['method']==m and x['node']==h]
   assert len(a)==15 and len(b)==99
   assert len({x['seed']for x in a+b})==16
   if m=='kf':assert sum(int(x['exact'])for x in a+b)==1599
   else:
    assert sum(int(x['native'])for x in a)+sum(int(x['passed'])for x in b)==1598
  fails=[x for x in rows('ng_blind_failures')if x['node']==h]
  assert {(x['case'],x['name'])for x in fails}=={('87',m)for m in ('baseline','kf','branch19')}
 print('Paired waveforms and incomplete stress runs OK')
if __name__=='__main__':
 inputs();lu();paired()
 for label in (['ng_late','ng_kfsm','ng_fleet','ng_mixcpu','ng_mixgpu','ng_mixtrace','ng_grids','ng_scale','ng_snap','ng_wire','ng_fresh','ng_clonecheck']+sys.argv[1:]):sweep(label)
 print('VERIFIED')
