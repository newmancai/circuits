"""Use only local original-control runs for auditing the optional plan lab."""
from pathlib import Path as P
import json,csv,sys,tarfile,hashlib,collections
here=P(__file__).absolute().parent
sys.path.insert(0,str(P('fieldlab').resolve()))
import importlib.util
mod=importlib.util.spec_from_file_location('rawcheck',P('fieldlab/audit.py'))
raw=importlib.util.module_from_spec(mod);mod.loader.exec_module(raw)
audit=raw.audit;effects=raw.effects
sys.path.insert(0,str(here))
from layouts import read,analyze
series=dict(ng_plancheck=('plan0',''),ng_plan=('planmain','kf/A,Aoff/A,A/B,A/I,A/ADC,I/IDC,snapshot/IDC,modelDC/IDC,kf/IDC,stock/IDC'),
            ng_tricheck=('tritest',''),ng_tri=('trimain','kf/Dfac,Dfac/D,D/K,D/DDC,Kfac/K,KDCfac/KDC,K/KDC,IDC/KDC,snapshot/KDC,kf/KDC,stock/KDC'))
def layouts():
 previous=None
 for host in audit.nodes:
  tag='planlayout'
  files=read(P(f'{host}-{tag}.tgz'))
  spec,rows=analyze(files)
  if not previous:previous=rows
  else:assert previous==rows
  assert spec==json.loads(P('planlab/templates.json').read_text())
 audit.out('plan_changes',rows)
def main(*labels):
 if not labels:layouts()
 contrasts=[]
 for label in labels or series:
  tag,tests=series[label]
  rows=raw.check(tag,label)
  for r in rows:
   assert r['native_exact']==r['native_lt_1mv']==r['native_uniform_lt_1mv']==r['official']=='100'
   if r['experiment']=='stock':continue
   def n(field):return int(float(r[field]or 0))
   cfg=json.loads(r['flags'])
   assert n('retried')==0 and n('checked_points')==n('points')==14050
   assert n('plan_calls')==138448 and n('plan_hits')==138440
   if cfg.get('H2_KF')=='2':assert n('plan_shadow')==n('plan_hits')
   if cfg.get('H2_COMPILE')=='1':
    assert n('schedule_exec')==135758 and n('schedule_ok')==135752
    if r['experiment'][0]in 'DK' and not r['experiment'].endswith('fac'):
     assert n('schedule_solve')==n('schedule_ok')
     if cfg.get('H2_KF')=='2':assert n('schedule_compared')==n('schedule_solve')
  if tests:contrasts+=list(effects.effects(label,[tuple(t.split('/'))for t in tests.split(',')]))
 if not labels:audit.out('plan_effects',contrasts)
 for r in contrasts:print(r['test'],r['reference'],r['candidate'],r['wins'],*[round(r[k],2)for k in ['median_delta_ms','p025_ms','p975_ms']])
if __name__=='__main__':main(*sys.argv[1:])
