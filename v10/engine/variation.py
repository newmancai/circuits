"""Unscored stress tests. Reorder original rows or interpolate two public
inputs without reading any external waveform. For each generated table
solve 100 fresh stock transients before comparing the candidates."""
import sys,random,csv,json,hashlib,math,shutil,re,statistics as st,os
from pathlib import Path as P
sys.path.insert(0,str(P('front').resolve()))
import fast,run as h
from expand import lib,load
from waves import metrics
src=P('publicsrc/task2')
def derive(d,mode,seed=758126):
 d.mkdir()
 a,ps,rows,z=load(src)
 r=random.Random(seed)
 ids=list(range(len(rows)));r.shuffle(ids)
 others=ids[33:]+ids[:33]
 mixed=[]
 for i,j in zip(ids,others):
  u=rows[i];v=rows[j]
  if mode=='permute':w=u[:]
  elif mode=='mix':
   blend=.25+.5*r.random()
   w=[str(x) if k.startswith('m_') or x==y else '%.12e'%((1.-blend)*float(x)+blend*float(y))for k,x,y in zip(ps,u,v)]
  elif mode=='local' or mode in ('clone25','clone50','clone66'):
   w=[str(x) if k.startswith('m_')or x==y else '%.12e'%(.95*float(x)+.05*float(y))for k,x,y in zip(ps,u,v)]
  else:raise ValueError(mode)
  mixed.append(w)
 if mode.startswith('clone'):
  count=100-int(mode[5:])
  first=list(dict.fromkeys(tuple(x)for x in mixed))[:count]
  assert len(first)==count
  src_indices=[mixed.index(list(line))for line in first]
  copy_map=[src_indices[k%count]for k in range(100)]
  mixed=[list(first[i%count])for i in range(100)]
 for n in [8,16,100]:
  deck=a+''.join(['.data ps\n',' '.join(ps)+'\n']+[' '.join(w)+'\n'for w in mixed[:n]])+'.enddata\n'+z.lstrip('\n')
  (d/f'public{n:02d}.sp').write_text(deck)
 with (d/'sweep.csv').open('w',newline='')as f:
  writer=csv.writer(f)
  writer.writerow(['row_id','golden']+ps)
  for k,w in enumerate(mixed,1):writer.writerow([k,f'golden/test_{k:03d}_tran.out']+w)
 shutil.copyfile(src/lib,d/lib)
 assert load(d)[2]==mixed
 old=set(map(tuple,rows))
 detail=dict(source='derived',mode=mode,seed=seed,from_indices=[i+1 for i in ids],
          unique=len(set(map(tuple,mixed))),original=sum(tuple(t)in old for t in mixed),input_sha=h.sha(d/'public100.sp'))
 if mode.startswith('clone'):detail['copy_map']=copy_map
 print('table',mode,detail['unique'],detail['original'],flush=True)
 return detail
def compare(base,d,cache):
 a=json.loads((base/'result.json').read_text());b=json.loads((d/'result.json').read_text())
 pairs=[]
 assert len(a['runs'])==len(b['runs'])==100
 for x,y in zip(a['runs'],b['runs']):
  i=x['idx'];fn=f'test_{i:03d}_tran.out'
  assert i==y['idx']==y['row']==x['row']
  orig=(base/fn).read_bytes();new=(d/fn).read_bytes()
  k=(i,y['hash'])
  if k not in cache:cache[k]=metrics(orig,new)
  result=cache[k]
  pairs.append(dict(idx=i,orig=x['hash'],candidate=y['hash'],exact=orig==new,passed=result['mae']<.001 and result['corr']>.9,
      uniform=result['uniform_mae']<.001 and result['uniform_corr']>.9,retried=bool(y.get('retried')),**result))
 print(d.name,'%.2f'%b['full_ms'],*[sum(x[k]for x in pairs)for k in ['exact','passed','uniform','retried']],flush=True)
 (d/'delta.json').write_text(json.dumps(pairs))
def main(root,exe,mode,rounds=1):
 d=P(root);detail=derive(d/'table',mode,int(os.getenv('SWEEP_SEED','758126')))
 (d/'derived.json').write_text(json.dumps(detail))
 fast.patch()
 cases=[('baseline',dict(backend='klu',binpath=os.getenv('NG_BASE','fork47/orig')))]
 def add(k,**e):
  opts=dict(H2_VERIFY=3,H2_SHADOW=1,H2_BEGIN=2,H2_ONE=1,H2_VECTOR=2,H2_DC_MODEL=1,H2_PREDICT='anchor',H2_SEED=101,H2_HOMOTOPY=12,H2_STRICT_RETRY=1)
  opts.update(e)
  cases.append((k,dict(binpath=exe+'/client',extra={a:str(b)for a,b in opts.items()if b is not None})))
 for _ in range(int(rounds)):
  if os.getenv('STUDY_COHORT'):
   assert 'void hh_checkpoint(void)' in P(exe,'fork.inc').read_text()
   methods=[('kf',0),('together',2),('snapshot',3)]
   random.Random(detail['seed']+len(cases)+ord(mode[-1])).shuffle(methods)
   for kind,group in methods:
    add(kind,H2_EXACT=1,H2_KF=1,H2_GROUP=group,H2_PREDICT=None,H2_SEED=None,H2_HOMOTOPY=None)
   continue
  add('exact',H2_EXACT=1,H2_PREDICT=None,H2_SEED=None,H2_HOMOTOPY=None)
  if os.getenv('BRANCH_STUDY'):
   runs=os.environ['BRANCH_STUDY'].split(',')
   for mode in runs:
    guard=mode.startswith('g');s=int(mode.lstrip('g'))
    name=('branch'if guard else 'kfescape')+str(s)if s else 'kf'
    add(name,H2_EXACT=1,H2_KF=1,H2_BRANCH=s,H2_NEWTON_GUARD=2 if guard else 0,H2_PREDICT=None,H2_SEED=None,H2_HOMOTOPY=None)
   continue
  add('fast',H2_TRAN_TRY=16)
  if os.getenv('TRUST_STUDY'):
   for k in range(10,14):add('br'+str(k),H2_TRAN_TRY=16,H2_TRUST=k)
   for k in (6,7,9):add('long'+str(k),H2_TRUST=k)
  else:
   add('forecast',H2_TRAN_TRY=16,H2_TRANSFER=1,H2_LAYOUT=3)
   add('slowguard',H2_TRUST=1)
   add('guard',H2_TRUST=2)
  add('shortguard',H2_TRUST=3,H2_TRAN_TRY=16)
  add('safe',H2_TRUST=4)
 (d/'jobs.json').write_text(json.dumps(cases))
 ref=d/'000--baseline'
 for i,(k,opts)in enumerate(cases):
  dest=d/f'{i:03d}--{k}'
  data=h.batch(dest,clients=16,n=100,root=d/'table',**opts)
  if k=='snapshot':
   assert sum(x.get('share_clone',0) for x in data['runs'])==100-detail['unique']
   assert not any(x.get('share_cold')for x in data['runs'])
  if k=='baseline':
   from expand import instantiate
   a,params,rows,z=load(d/'table')
   a=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
   for row,vals in enumerate(rows,1):
    assert (dest/f'{row:03d}.sp').read_bytes()==instantiate(a,params,vals,z,True),row
 cache={}
 for i,(k,opts)in enumerate(cases):
  compare(ref,d/f'{i:03d}--{k}',cache)
 print('FINISHED',flush=True)
if __name__=='__main__':main(*sys.argv[1:])
