"""Re-audit full sweep archives. Read files as bytes, never extract the tar.
Validated on CPython 3.12+, NumPy. Timing is not replayed by this script."""
from pathlib import Path as P
import hashlib,math,json,csv,sys,collections,statistics,tarfile,os,re
import numpy as np
sys.path.insert(0,str(P('sweep').resolve()))
from waves import text
from requests import analyze
med=statistics.median
nodes=['g0010','g0011'];root=P('publicsrc/task2')
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
 h=hashlib.sha256()
 with p.open('rb')as f:
  for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
 return h.hexdigest()
def index(p):
 groups=collections.defaultdict(dict)
 with tarfile.open(p,'r|gz')as t:
  for member in t:
   if not member.isfile():continue
   d,_,k=member.name.rpartition('/')
   if k in ['check.json','result.json','broker.log','service.bin']or k.endswith(('_tran.out','.cpu')):
    assert k not in groups[d]
    groups[d][k]=t.extractfile(member).read()
 return groups
def out(name,rows):
 if not rows:return
 dest=P('proof',name+'.csv');dest.parent.mkdir(exist_ok=True)
 with dest.open('w',newline='',encoding='utf8')as f:
  writer=csv.DictWriter(f,list(dict.fromkeys(k for row in rows for k in row)))
  writer.writeheader();writer.writerows(rows)
def readcsv(name):return list(csv.DictReader(P('proof',name+'.csv').open(encoding='utf8')))
def rkey(i):return 'test_%03d_tran.out'%i
def measures(a,b):
 grid=np.linspace(0.,a[0,-1],4097)
 def corr(aa,bb):
  ax=aa-aa.mean();bx=bb-bb.mean()
  return min(1.,float((ax*bx).sum()/np.sqrt(np.sum(ax*ax)*np.sum(bx*bx))))
 f=[[],[],[],[],[]]
 for j in range(1,3):
  g=a[j];v=np.interp(a[0],b[0],b[j])
  u=np.interp(grid,a[0],a[j]);z=np.interp(grid,b[0],b[j])
  for k,val in enumerate([np.abs(g-v).mean(),corr(g,v),np.abs(g-v).max(),np.abs(u-z).mean(),corr(u,z)]):f[k].append(float(val))
 return [max(f[0]),min(f[1]),max(f[2]),max(f[3]),min(f[4])]
def name(k):return k.split('/')[-1].split('--')[-1]
def load_refs():
 refs=index(P('g0010-pbase.tgz'))['pbase/brace'];other=index(P('g0011-pbase.tgz'))['pbase/brace']
 inputs={}
 for i in range(1,101):
  k=rkey(i);assert refs[k]==other[k]
  inputs[i]=(sha(refs[k]),np.array(text(refs[k])),np.array(text((root/'golden'/k).read_bytes())))
 return inputs
def summarize(tag,node,prefix,files,ref,cache):
 v=json.loads(files['result.json']);r=v['runs'];c=json.loads(files['check.json'])
 assert v['host'].split('.')[0]==node and len(r)==len(c)
 assert len(r)==v['n']*v.get('loops',1)
 assert abs(v['full_ms']-v['wall_ms']-v['teardown_ms'])<1.e-4 and v['full_ms']>=v['wall_ms']>=max(x['end_ms']for x in r)-.002
 assert sorted(x['idx'] for x in r)==list(range(1,len(r)+1))
 if len(r)==100:assert sorted(x['row']for x in r)==list(range(1,101))
 label=name(prefix)
 base=dict(tag=tag,host=node,experiment=label,trial=prefix.split('/')[-1],cpu=len(v['cores']),clients=v['clients'],cards=v['cards'],n=len(r),method=v['backend'])
 cases=[];native=uniform=exact=official=arch=arch_u=0
 for x,y in zip(r,c):
  idx=x['idx'];j=x['row']
  assert idx==y['idx']and j==y['row']and 1<=j<=100
  b=files[rkey(idx)];key=sha(b);assert key==y['output']
  test=(j,key)
  if test not in cache:
   q=np.asarray(text(b),dtype='<f8')
   a,goldref,gold=ref[j]
   nativeq=measures(goldref,q)
   target=measures(gold,q)
   cache[test]=(int(a==key),nativeq,target,sha(q.T.tobytes(order='C')),len(q[0]))
  e,m,ag,sig,points=cache[test]
  assert sig==x['hash'] and points==x['points']==y['points'],(prefix,idx)
  assert all(abs(ag[k]-y[field])<3.e-11 for k,field in enumerate(['mae','corr','peak','uniform_mae','uniform_corr'])),(prefix,idx,ag,y['mae'])
  assert y['official']==('*** ALL CHECKS PASSED ***'in y['log']) and '2 signal(s)'in y['log']
  def ok(m):return m[0]<.001 and m[1]>.9
  def oku(m):return m[3]<.001 and m[4]>.9
  assert y['accuracy']==ok(ag)
  exact+=e;native+=ok(m);uniform+=oku(m);official+=y['official'];arch+=ok(ag);arch_u+=oku(ag)
  if x.get('checked_points',0):
   assert x.get('no_solve')==0 and x['checked_points']==points and x['accepted_eta']<1.e-10,(prefix,j,points,x['checked_points'])
  cases.append(dict(idx=idx,original_match=e,sha=key,points=points,official=int(y['official']),mae=m[0],corr=m[1],peak=m[2],time_mae=m[3],time_corr=m[4],archive_mae=ag[0],archive_corr=ag[1],archive_time_mae=ag[3],archive_time_corr=ag[4],original_ok=int(ok(m)),archived_ok=int(ok(ag)),
    **{k:x[k]for k in ('start_ms','ng_ms','queue_ms','response_ms','end_ms','retried','solves','dccalls','dcsuccess','accepted_pred','accepted_eta','accepted_component','accepted_norm','checked_points','rejected','unconverged','warm','factor_us','solve_us','load_us','ni_us','pack_us','commit_us','math_us','total_iters','tran_iters','dc_us','native_fallback','rescue','fallback')if k in x}))
 a=dict(base,exe_sha=v['exe_sha'],service_sha=v.get('service_sha')or '',flags=json.dumps(v.get('extra'),sort_keys=True,separators=(',',':')))
 a.update({k:v[k]for k in ['full_ms','wall_ms','teardown_ms','prep_ms','parsed_ms','raw_done_ms'] if k in v})
 a.update(throughput=len(r)*1000/v['full_ms'],official=official,native_lt_1mv=native,native_exact=exact,native_uniform_lt_1mv=uniform,archive_lt_1mv=arch,archive_uniform_lt_1mv=arch_u)
 for k in ['mae','corr','time_mae','time_corr','peak','archive_mae','archive_corr','archive_time_mae','archive_time_corr']:
  vals=[x[k]for x in cases];a[k+'_median']=med(vals);a[k+'_worst']=(min if 'corr'in k else max)(vals)
 for k in ['response_ms','ng_ms','queue_ms']:
  for q in [50,95,99]:a[k+'_p'+str(q)]=float(np.percentile([l[k]for l in r],q))
 for k in ['points','solves','checked_points','accepted_pred','dccalls','dcsuccess','retried','failed_ms','warm','steps','accepted','rejected','unconverged','total_iters','tran_iters','loads','mos','bypasses','native_fallback','fallback','gpu','rescue','calls','success','eligible','tried','hits','exact','conv_sync','full_sync','applied','discarded','large_eta','validations']:
  if any(k in x for x in r):a[k]=sum(x.get(k,0)for x in r)
 for k in sorted({k for x in r for k in x if k.startswith(('plan_','branch_','factor_plan_','cache_', 'peer_', 'exp_', 'log_', 'share_', 'panel_', 'fc_', 'exact_', 'schedule_'))}):
  if all(isinstance(x.get(k,0),(int,float))for x in r):
   a[k]=sum(x.get(k,0)for x in r)
   for row,x in zip(cases,r):row[k]=x.get(k,0)
 for k in ['ni_us','factor_us','solve_us','load_us','dc_us','math_us','pack_us','commit_us','rpc_us','dc_wait_us']:
  if any(k in x for x in r):a[k[:-3]+'_ms_sum']=sum(x.get(k,0)for x in r)*.001
 for k in ['accepted_eta','accepted_component','accepted_norm','correction_v','max_eta']:
  if any(k in x for x in r):a[k]=max(x.get(k,0)for x in r)
 if 'service.bin'in files:
  a.update(analyze(files['service.bin'],files.get('broker.log',b'').decode(errors='replace'),v))
  if any(k.endswith('.cpu')for k in files):
   from requests import overlap
   a.update(overlap(files,v))
 return a,cases
def aggregate(ledger):
 d=collections.defaultdict(list)
 for row in ledger:d[row['tag'],row['experiment']].append(row)
 groups=[]
 for (tag,exp),v in d.items():
  stamp=dict(tag=tag,experiment=exp,reps=len(v))
  assert {x['host']for x in v}==set(nodes)
  keys=list(dict.fromkeys(k for x in v for k in x))
  for k in keys:
   if k=='method':
    stamp[k]=','.join(sorted(set(x[k]for x in v)))
    continue
   if k in ['host','trial','flags','exe_sha','service_sha','tag','experiment']:continue
   z=[float(x[k])for x in v if x.get(k,'')!='']
   if not z:continue
   if k in ['official','native_lt_1mv','native_exact','archive_lt_1mv','archive_uniform_lt_1mv','native_uniform_lt_1mv']or 'corr_worst'in k:stamp[k]=min(z)
   elif k in ('accepted_eta','accepted_component','accepted_norm','max_eta')or k.endswith('_worst'):stamp[k]=max(z)
   else:stamp[k]=med(z)
  for h in nodes:stamp[h+'_ms']=med(float(x['full_ms'])for x in v if x['host']==h)
  vals=[float(x['full_ms'])for x in v]
  stamp.update(lo=min(vals),hi=max(vals),q1=np.percentile(vals,25),q3=np.percentile(vals,75),total_retries=sum(float(x.get('retried')or 0) for x in v))
  groups.append(stamp)
 return groups
def batch(tags,label):
 ref=load_refs();cache={};ledger=[];indexes=[];sample=[]
 for tag in tags:
  for node in nodes:
   p=P(f'{node}-{tag}.tgz')
   a=index(p);assert a
   indexes.append(dict(tag=tag,host=node,sha256=digest(p),bytes=p.stat().st_size,sets=len(a)))
   shown=set()
   for prefix,b in a.items():
    if 'result.json'not in b:continue
    item,rows=summarize(tag,node,prefix,b,ref,cache)
    if tag=='cpugrid':
     assert prefix.split('/')[1]=='k'+str(item['cpu'])
     item['tag']='cpugrid'+str(item['cpu'])
    ledger.append(item)
    pair=(item['tag'],name(prefix))
    if pair not in shown:
     sample.extend(dict(tag=item['tag'],host=node,experiment=name(prefix),trial=item['trial'],**x)for x in rows)
     shown.add(pair)
   print('checked',tag,node,len(a),'outputs',len(cache),flush=True)
 out(label+'_runs',ledger);out(label+'_summary',aggregate(ledger));out(label+'_samples',sample);out(label+'_archives',indexes)
if __name__=='__main__':batch(sys.argv[2:],sys.argv[1])
