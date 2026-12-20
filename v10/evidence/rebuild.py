"""Read only the evidence archives. Recompute key reports in a NEW directory.
Usage from the unpacked kit: python3 -B evidence/rebuild.py <dest> core [services] [extra]
Local dependencies: Python 3.12+, NumPy, standard library. No hardware needed.
No tar member is extracted or executed. Existing proof tables remain intact.
"""
from pathlib import Path as P
import csv,sys,subprocess as sp,os,re,shutil,hashlib,math
if not __debug__:raise ValueError('do not use -O')
def digest(p):
 with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def stage(src,d):
 assert src.is_file() and not src.is_symlink()
 target=d/src;target.parent.mkdir(exist_ok=True,parents=True)
 try:os.link(src,target)
 except OSError:shutil.copyfile(src,target)
def frame(p):return list(csv.DictReader(p.open(encoding='utf-8-sig')))
def same(x,y):
 if x==y:return True
 try:return math.isclose(float(x),float(y),rel_tol=1e-9,abs_tol=1e-11)
 except (ValueError,TypeError):return False
def check(d,name,key,compare):
 p=P('proof',name+'.csv')
 def mapped(q):
  table=frame(q);z={tuple(x[k]for k in key.split()):x for x in table}
  assert len(z)==len(table),q
  return z
 a=mapped(p);b=mapped(d/p)
 assert set(a)==set(b),(name,set(a)^set(b))
 for group,x in a.items():
  for attr in compare.split():
   assert same(x[attr],b[group][attr]),(name,group,attr,x[attr],b[group][attr])
 print('MATCH',name,len(a),'groups',flush=True)
def rebuild(folder='audit_out',*parts):
 parts=parts or ('core',)
 assert 'core'in parts and len(set(parts))==len(parts) and set(parts)<={'core','services','extra'}
 d=P(folder)
 assert re.fullmatch('[A-Za-z0-9_][A-Za-z0-9_.-]*',folder)
 d.mkdir();(d/'proof').mkdir()
 stage(P('live/compare.py'),d)
 for folder in ['sweep','evidence','publicbench']:
  for p in P(folder).glob('*.py'):stage(p,d)
 for sub in ['task1','task2']:
  folder=P('publicsrc',sub)
  for line in (folder/'SHA256SUMS').read_text().splitlines():
   h,r=line.split(None,1)
   assert '..'not in P(r).parts and not P(r).is_absolute() and digest(folder/r)==h
   stage(folder/r,d)
  stage(folder/'SHA256SUMS',d)
 for part in parts:
  for l in P('EVIDENCE-'+part+'.sha256').read_text().splitlines():
   h,name=l.split('  ',1);p=P(name)
   assert (re.fullmatch('g001[01]-[a-zA-Z0-9_.-]+\\.tgz',name)or name=='proof/'+part+'_index.csv')and h==digest(p),name
   if name.endswith('.tgz'):stage(p,d)
 def run(script,*args):
  print('Recompute',script,*args,flush=True)
  with (d/'audit.log').open('ab')as log:
   sp.run([sys.executable,'-B',script,*args],cwd=d,stdout=log,check=True)
 run('publicbench/tables.py',*'pubcpu pubsingle pubconfirm pubmg pubcanon pubteam8 pubmethod pubops5 publegacy pubmatch08'.split())
 run('publicbench/operators.py')
 run('evidence/release.py')
 run('evidence/compact.py')
 check(d,'release9','case','lu1_io lu2_io lu4_io lu8_io dss_best_io our_best_io our_best_proxy io_cpu_best')
 check(d,'operator_summary','case backend','indexed raw io eta rel2')
 run('evidence/grid.py')
 run('evidence/pathways.py','motiona')
 run('evidence/variations.py','ng_blind','blind16')
 run('evidence/supplement.py')
 run('evidence/variations.py','ng_ratios','ratiosD')
 for file in ['ng_blind_summary','ng_ratios_summary']:
  check(d,file,'kind method','full_ms worst_native worst_uniform worst_exact mae_mV')
 jobs=dict(ng_late='late1',ng_snap='snapD',ng_clonecheck='cs1',ng_kfsm='kfsma',ng_fresh='fresh',ng_grids='gridsense',ng_scale='cpugrid')
 if 'services'in parts:jobs.update(ng_fleet='fleetA',ng_wire='wireD',ng_mixgpu='mixgpuA',ng_mixcpu='mixcpuA',ng_mixtrace='mixtraceA')
 if 'extra'in parts:
  run('evidence/reuse.py')
  check(d,'reuse_solve','host tag','frames median_changed_columns median_changed_entries fresh_strict ir_strict')
  jobs.update(ng_factors='fcfirst')
 for name,tag in jobs.items():
  run('evidence/task2.py',name,tag)
  check(d,name+'_summary','tag experiment','reps full_ms native_lt_1mv native_uniform_lt_1mv native_exact official archive_lt_1mv archive_uniform_lt_1mv')
 if 'services'in parts:
  run('evidence/effects.py')
  check(d,'paired_effects','test reference candidate','wins median_delta_ms p025_ms p975_ms')
 print('REBUILT AND CHECKED',d)
if __name__=='__main__':rebuild(*sys.argv[1:])
