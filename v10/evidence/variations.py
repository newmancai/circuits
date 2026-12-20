"""Recheck every derived input, independent baseline, SHA and wave.
Derived cases never inherit the official verification bit from Public100."""
from task2 import P,tarfile,sha,nodes,json,np,measures,out,text,digest,rkey
import statistics as st,collections,sys,random
from expand import read_table,lib
src=P('publicsrc/task2')
a,p,original,last=read_table((src/'public100.sp').read_bytes())
def verify_input(metadata,source,model):
 assert sha(source)==metadata['input_sha']
 assert model==(src/lib).read_bytes()
 s,params,values,end=read_table(source)
 assert s==a and params==p and last.strip()==end.strip() and len(values)==100
 rng=random.Random(metadata['seed'])
 ids=list(range(100));rng.shuffle(ids)
 assert [j+1 for j in ids]==metadata['from_indices']
 if metadata['mode'].startswith('clone'):
  size=100-int(metadata['mode'][5:])
  assert metadata['unique']==size
  first=[];positions=[]
  for k,i in enumerate(ids):
   j=ids[(k+33)%100]
   line=[x if name.startswith('m_')or x==y else '%.12e'%(0.95*float(x)+0.05*float(y))for name,x,y in zip(params,original[i],original[j])]
   if line not in first:first.append(line);positions.append(k)
  assert metadata['copy_map']==[positions[k%size]for k in range(100)]
  assert len(first)>=size and values==[first[k%size]for k in range(100)]
  return values
 for k,i in enumerate(ids):
  j=ids[(k+33)%100];sample=values[k]
  u=original[i];v=original[j]
  if metadata['mode']=='permute':assert sample==u
  else:
   w=.05 if metadata['mode']=='local'else .25+.5*rng.random()
   for feature,x,y,z in zip(params,u,v,sample):
    if feature.startswith('m_') or x==y:assert z==x
    else:assert abs(float(z)-((1-w)*float(x)+w*float(y)))<=6.e-12*abs(float(z))
 return values
def get(fn):
 m={}
 with tarfile.open(fn,'r|gz') as tar:
  for f in tar:
   if not f.isfile():continue
   if f.name.endswith(('/jobs.json','/derived.json','/public100.sp','/'+lib,'/result.json','/delta.json','.out')):
    assert f.name not in m
    m[f.name]=tar.extractfile(f).read()
 return m
def audit(tag,node,m,anchors,rows,samples,failures):
 for key in m:
  if not key.endswith('/derived.json'):continue
  label=key.rsplit('/',1)[0];meta=json.loads(m[key]);prefix=label+'/'
  v=verify_input(meta,m[prefix+'table/public100.sp'],m[prefix+'table/'+lib])
  if not m[label+'.out'].strip().endswith(b'FINISHED'):
   import re
   prefix0=prefix+'000--baseline/'
   finished=sum(prefix0+rkey(i)in m for i in range(1,101))
   candidates=[i for i in range(1,101) if prefix0+rkey(i) not in m]
   assert 'RuntimeError:' in m[label+'.out'].decode(errors='ignore') and finished and prefix0+'result.json' not in m
   assert len(candidates)==1 and f'test_{candidates[0]:03d}'.encode() in m[label+'.out']
   failures.append(dict(source=tag,host=node,folder=label,seed=meta['seed'],stock_completed=finished,
      stock_failed=','.join(map(str,candidates)),stage='stock',input_sha=meta['input_sha']))
   continue
  ref=prefix+'000--baseline/'
  memo={};cases=json.loads(m[prefix+'jobs.json'])
  assert cases[0][0]=='baseline'
  for ord_,(k,options) in enumerate(cases):
   z=prefix+f'{ord_:03d}--{k}/'
   data=json.loads(m[z+'result.json']);delta=json.loads(m[z+'delta.json'])
   assert data['host'].split('.')[0]==node and data['n']==len(delta)==len(data['runs'])==100
   assert len(data['cores'])==data['clients']==16 and data['cards']==0
   if k=='snapshot':
    assert sum(int(q.get('share_clone',0))for q in data['runs'])==100-meta['unique']
    assert sum(int(q.get('share_emitted',0))for q in data['runs'])==100-meta['unique']
    assert not any(q.get('share_cold')for q in data['runs'])
   assert abs(data['full_ms']-data['wall_ms']-data['teardown_ms'])<1.e-5
   head=dict(source=tag,experiment=label,kind=meta['mode'],seed=meta['seed'],method=k,host=node)
   hist=[]
   for i,(x,d) in enumerate(zip(data['runs'],delta),1):
    assert i==x['idx']==x['row']==d['idx']
    g=m[ref+rkey(i)];b=m[z+rkey(i)]
    hs=sha(b);base=sha(g)
    ag=(meta['input_sha'],i)
    assert anchors.setdefault(ag,base)==base
    if (i,hs) not in memo:
     vector=np.asarray(text(b),dtype='<f8')
     memo[i,hs]=(measures(np.asarray(text(g)),vector),sha(vector.T.tobytes(order='C')),len(vector[0]))
    hit,wave,size=memo[i,hs]
    assert wave==x['hash']==d['candidate']and size==x['points']
    assert all(abs(hit[n]-d[lab])<3e-11 for n,lab in enumerate(('mae','corr','peak','uniform_mae','uniform_corr')))
    ok=hit[0]<.001 and hit[1]>.9
    steady=hit[3]<.001 and hit[4]>.9
    assert ok==d['passed']and steady==d['uniform']and (b==g)==d['exact']
    if ord_:
     assert x['checked_points']==size and x['no_solve']==0 and x['accepted_eta']<=1.e-10
    row=dict(head,idx=i,base_index=meta['from_indices'][i-1],exact=int(b==g),native=int(ok),uniform=int(steady),mae_mV=1000*hit[0],uniform_mV=1000*hit[3],corr=hit[1],peak_mV=1000*hit[2],retries=int(x['retried']),eta=x.get('accepted_eta',0),reference=base,sha256=hs)
    if 'copy_map' in meta:row['base_index']=meta['from_indices'][meta['copy_map'][i-1]]
    hist.append(row)
    if not (ok and steady):samples.append(row)
   rows.append(dict(head,sha256=meta['input_sha'],unique=meta['unique'],full_ms=data['full_ms'],
        **{a:sum(v[a]for v in hist)for a in ('exact','native','uniform','retries')},
        **{a:max(v[a]for v in hist)for a in ('mae_mV','uniform_mV','eta','peak_mV')}))
def main(tags,stem):
 anchors={};rows=[];samples=[];archives=[];failures=[]
 for tag in tags:
  for node in nodes:
   path=P(node+'-'+tag+'.tgz')
   m=get(path)
   archives.append(dict(tag=tag,node=node,sha=digest(path),bytes=path.stat().st_size))
   audit(tag,node,m,anchors,rows,samples,failures)
   print('checked',node,tag,len(rows),flush=True)
 out(stem+'_runs',rows);out(stem+'_misses',samples);out(stem+'_archives',archives)
 out(stem+'_incomplete',failures)
 group=collections.defaultdict(list)
 for r in rows:group[r['source'],r['kind'],r['method']].append(r)
 reduced=[]
 for (src,kind,k),v in sorted(group.items()):
  assert {x['host'] for x in v}==set(nodes)
  row=dict(source=src,kind=kind,method=k,tables=len(set(x['seed']for x in v)),reps=len(v),
           full_ms=st.median(x['full_ms']for x in v),worst_native=min(x['native']for x in v),worst_uniform=min(x['uniform']for x in v),
           worst_exact=min(x['exact']for x in v),median_retry=st.median(x['retries']for x in v),
           mae_mV=max(x['mae_mV']for x in v),uniform_mV=max(x['uniform_mV']for x in v),failed_both_or_either=len(set((x['seed'],x['idx'])for x in samples if x['source']==src and x['kind']==kind and x['method']==k)))
  reduced.append(row)
 out(stem+'_summary',reduced)
if __name__=='__main__':main(sys.argv[2:],sys.argv[1])
