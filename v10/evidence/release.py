"""Audit the two independent-node builds. 'release9' solver vs cuDSS.
    python3 -B evidence/release.py
Use local tgz archives; never extract untrusted archive members.
"""
from pathlib import Path as P
import csv,hashlib,json,re,sys,tarfile,math,statistics as st,collections
sys.path.insert(0,str(P('publicbench').resolve()))
import tables as t
def rows(name):return list(csv.DictReader(P(name).open(encoding='utf-8-sig')))
def digest(p):
 h=hashlib.sha256()
 with P(p).open('rb')as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def parse(data,k):
 q=[t.vals(x)for x in data.splitlines()if x.startswith(k+' ')]
 return q[-1] if q else {}
def stat(k,v):return st.median(float(x[k])for x in v)
def main():
 root=P('publicsrc/task1')
 cases=rows(root/'cases.csv')
 meta={x['case']:dict(x,actual=digest(root/x['input']))for x in cases}
 files=[];log=[];piece=[]
 for label in ('new9a','kmain','release9'):
  rec=list(t.ledger(label))
  assert all(r['valid'] and r['cpus']==16 and r['input']==meta[r['case']]['actual']for r in rec)
  assert len(rec)=={'new9a':72,'release9':612,'kmain':110}[label]
  log+=rec
  for host in t.nodes:
   path=host+'-'+label+'.tgz'
   files.append(dict(label=label,host=host,bytes=P(path).stat().st_size,sha256=digest(path)))
   with tarfile.open(path)as z:
    assert 'AUDITED' in t.read(z,label+'.out').decode()
    for r in rec:
     if r['host']!=host or r['method']!='lu' or label!='release9':continue
     s=t.read(z,label+'/'+r['name']).decode()
     fields={k:parse(s,k)for k in ['matrix','shape','routing','construction','branch_probe','partition','frontend','probe','custom']}
     w=dict(case=r['case'],host=host,cards=r['cards'],rep=r['rep'],file=r['name'],pq=r['pq'],plan=r['plan'])
     for k,h in fields.items():w.update({k+'_'+key:v for key,v in h.items()})
     w['fill_stored']=int(w['shape_lu'])/int(meta[r['case']]['stored_entries'])
     assert int(w['shape_n'])==int(meta[r['case']]['n'])
     w.update(io_ms=r['io'],first_ms=r['first'],resident_ms=r['resident'])
     if r['cards']>1:
      work=[t.vals(v)for v in s.splitlines()if v.startswith('branch worker=')]
      assert len(work)==r['cards'] and w['branch_probe_fallback']=='0'
      assert {int(v['worker'])for v in work}==set(range(r['cards']))
      w.update(active=sum(int(v['pivots'])>0 for v in work))
      for k in ['pivots','panels','tiles','schur','request','send']:
       vs=[int(v[k]) for v in work]
       w[k+'_sum']=sum(vs);w[k+'_min']=min(vs);w[k+'_max']=max(vs)
     piece.append(w)
 t.csvout('proof/release_archives.csv',files);t.csvout('proof/release_process.csv',log)
 t.csvout('proof/release_plan.csv',piece)
 methods=t.digestg(log,['tag','case','method','kind','cards'])
 t.csvout('proof/release_methods.csv',methods)
 docs=rows('proof/public9.csv');ref={q['case']:q for q in docs}
 summary=[];profiles=[]
 for name,info in meta.items():
  test=[l for l in methods if l['case']==name and l['tag']=='release9' and l['method']!='cli']
  group=[l for l in log if l['case']==name and l.get('pq')]
  assert len(set((q['input'],q['pair'])for q in group))==1
  # The thin execution path changes a numeric kernel, never the ordering.
  assert len(set((q['pq'],q['plan']) for q in group))==1,name
  a=dict(case=name,n=info['n'],stored=info['stored_entries'],nnz=info['canonical_nnz'])
  for g in [1,2,4,8]:
   v=[r for r in piece if r['case']==name and r['cards']==g]
   assert len(v)==6
   b=dict(case=name,cards=g,procs=len(v),policy=v[0]['routing_policy'])
   for k in ['shape_lu','shape_useful','shape_levels','shape_nodes','shape_blocks','shape_hubs','shape_forced','routing_zero_diag','fill_stored','custom_match_ms','custom_order_ms','custom_symbolic_ms','frontend_analyze_ms','frontend_factor_ms','frontend_plan_ms','probe_factor_forward','probe_back','probe_check','partition_cut','active','branch_probe_prefix_merge','branch_probe_suffix','branch_probe_down','branch_probe_residual','pivots_min','pivots_max','tiles_min','tiles_max','schur_sum','request_sum','send_sum','io_ms','first_ms','resident_ms']:
    if k in v[0]:b[k]=stat(k,v)
   profiles.append(b)
   if g==1:a.update({k:b[k] for k in ['policy','shape_lu','fill_stored','shape_levels']})
   for r in (r for r in test if r['cards']==g):
    assert r['complete']
    stem=r['method']+str(g)
    for metric in ['io','first','proxy','resident','eta','rel2','low_ms','high_ms','g0010','g0011']:a[stem+'_'+metric]=r[metric]
  for kind,key in [('lu','our'),('cu','dss')]:
   for m in ('io','proxy','resident'):
    winner=min((r for r in test if r['kind']==kind),key=lambda q:q[m])
    a[key+'_best_'+m]=winner[m];a[key+'_best_'+m+'_by']=winner['method']+'@'+str(winner['cards'])
  for k in ['io_cpu_best','io_cpu_best_by','proxy_cpu_best','proxy_cpu_best_by','io_cu08_best','io_cu08_best_by']:
   a[k]=ref[name][k]
  a.update(speedup_vs_dss=a['dss_best_io']/a['lu1_io'],speedup_vs_cpu=float(a['io_cpu_best'])/a['lu1_io'],scaling=a['lu1_io']/a['our_best_io'],speedup_proxy=a['dss_best_proxy']/a['lu1_proxy'])
  summary.append(a)
 t.csvout('proof/release9.csv',summary);t.csvout('proof/release_profile.csv',profiles)
 for k in ['speedup_vs_dss','speedup_vs_cpu','scaling','speedup_proxy']:
  print(k,st.geometric_mean(x[k]for x in summary),sum(x[k]>1 for x in summary))
 print('active',collections.Counter((r['cards'],r['active'])for r in piece if r['cards']>1))
if __name__=='__main__':main()
