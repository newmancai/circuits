"""Verify every paired waveform after receiving the perturbation archives."""
from pathlib import Path as P
import tarfile,csv,json,collections,struct,io,hashlib,statistics as st,sys
def write(k,rows):
 if not rows:return
 with P('proof',k+'.csv').open('w',encoding='utf8',newline='')as f:
  w=csv.DictWriter(f,list(dict.fromkeys(s for d in rows for s in d)))
  w.writeheader();w.writerows(rows)
def digest(b):return hashlib.sha256(b).hexdigest()
def shape(row):
 assert len(row)in (94,95)  # the distributed CSV also includes a sample-count field
 return digest(struct.pack('<92d',*map(float,row[-92:])))
def read_csv(blob):return list(csv.reader(io.StringIO(blob.decode('utf8'))))[1:]
def one(tag,host):
 path=P(f'{host}-{tag}.tgz');sets=collections.defaultdict(dict)
 with tarfile.open(path,'r|gz')as t:
  for f in t:
   if not f.isfile():continue
   bits=f.name.split('/',2)
   if len(bits)<3:continue
   key=bits[-1]
   if not key.endswith(('result.json','report.json','jobs.json','public100.sp','sweep.csv','_tran.out')):continue
   a=sets[bits[1]];assert key not in a
   a[key]=t.extractfile(f).read()
 for k in sorted(sets):
  yield k,sets[k]
def main(tag='pblind'):
 ledger=[];failed=[];ids={};new=set()
 source={shape(x)for x in read_csv(P('publicsrc/task2/sweep.csv').read_bytes())}
 summaries=[];allcases=[];man=[]
 for h in ['g0010','g0011']:
  name=P(f'{h}-{tag}.tgz')
  with name.open('rb')as f:man.append(dict(host=h,tag=tag,bytes=name.stat().st_size,sha256=hashlib.file_digest(f,'sha256').hexdigest()))
  cnt=0
  for case,b in one(tag,h):
   s=json.loads(b['report.json']);meta=s['input'];mode=meta['mode'];seed=meta['seed']
   assert s['host'].split('.')[0]==h and digest(b['table/public100.sp'])==meta['input_sha']
   params=read_csv(b['table/sweep.csv']);assert len(params)==100
   key=(mode,seed);refhashes=[]
   active=[i for i in range(1,101)if i not in s['failed']]
   for i in s['failed']:
    failed.append(dict(tag=tag,host=h,kind=mode,seed=seed,index=i,**s['status']))
   for k in ['stock']+s['methods']:
    rec=b.get(k+'/result.json');full=not s['failed']
    if rec is None:assert k=='stock' and not full
    run=json.loads(rec) if rec else None
    if run:
     first=64 if tag in ('preuse','pstencil','psweep','pdeep') else 32
     assert run['cores']==list(range(first,first+16)) and len(run['runs'])==len(active)
    def total(n):return sum(int(x.get(n,0))for x in run['runs'])if run else 0
    exact=0;matched={}
    if k!='stock':matched={x['index']:x for x in s['cases']if x['method']==k};assert len(matched)==len(active)
    for j,i in enumerate(active,1):
     ref=b[f'stock/test_{i:03d}_tran.out'];tar=b[f'{k}/test_{i if k=="stock" else j:03d}_tran.out']
     exact+=int(ref==tar)
     if k=='stock':
      identity=shape(params[i-1]);hsh=digest(ref)
      assert ids.setdefault((key,i),(identity,hsh))==(identity,hsh)
      if identity not in source:new.add(identity)
      if h=='g0010':allcases.append(dict(tag=tag,kind=mode,seed=seed,idx=i,parameter_sha=identity,stock_sha=hsh))
     else:
      q=matched[j];assert q['original_index']==i and q['reference']==digest(ref) and q['candidate']==digest(tar)and q['exact']==(ref==tar)
      x=run['runs'][j-1]
      assert x['idx']==j and x['checked_points']==x['points']and x['no_solve']==0 and x['accepted_eta']<=1.e-10
    eta=max((x.get('accepted_eta',0.)for x in run['runs']),default=0)if run else 0.
    if k.endswith('check'):
     assert total('schedule_compared')==total('schedule_solve')and total('plan_hits')==total('plan_shadow')>0
    ledger.append(dict(tag=tag,host=h,kind=mode,seed=seed,input_sha=meta['input_sha'],method=k,complete=int(full),
      n=len(active),exact=exact,full_ms=run['full_ms']if full else '',accepted_eta=eta,checked_points=total('checked_points'),
      retries=total('retried'),specialized=total('schedule_exec'),success=total('schedule_ok'),plan=total('plan_calls'),
      solve=total('schedule_solve'),compared=total('schedule_compared'),shadow=total('plan_shadow'),clones=total('share_clone'),
      state_hits=total('state_hits'),state_checked=total('state_checked'),paired=total('state_paired'),
      failed_probe_ms=s.get('elapsed_ms',{}).get(k if k=='stock'else k+'_noscore','') if not full else ''))
   cnt+=1
  print(h,'tables',cnt)
 assert cnt and 2*len(ids)==sum(x['n']for x in ledger if x['method']=='stock')
 for mode in sorted(set(x['kind']for x in ledger)):
  for k in sorted(set(x['method']for x in ledger)):
   items=[x for x in ledger if (x['kind'],x['method'])==(mode,k)]
   times=[x['full_ms']for x in items if x['complete']]
   summary=dict(tag=tag,kind=mode,method=k,nodes=2,tables=len(items)//2,n=sum(x['n']for x in items)//2,
     exact_g0010=sum(x['exact']for x in items if x['host']=='g0010'),exact_g0011=sum(x['exact']for x in items if x['host']=='g0011'),
     valid_timing_batches=len(times),full_ms=st.median(times)if times else '',max_eta=max(x['accepted_eta']for x in items),
     total_retries=sum(x['retries']for x in items),total_plan=sum(x['plan']for x in items),total_compared=sum(x['compared']for x in items),
     total_shadow=sum(x['shadow']for x in items),total_specialized=sum(x['specialized']for x in items))
   print(mode,k,summary['n'],summary['exact_g0010'],summary['exact_g0011'],summary['full_ms'])
   summaries.append(summary)
 for key,rows in [('runs',ledger),('failures',failed),('archives',man),('cases',allcases),('summary',summaries)]:write('plan_'+tag+'_'+key,rows)
 print('paired inputs',len(ids),'distinct paired parameters outside Public100',len(new),'unsolved',len(failed)//2)
if __name__=='__main__':main(*sys.argv[1:])
