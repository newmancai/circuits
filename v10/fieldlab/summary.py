"""Exact upper bounds for reuse of selected device expressions.
Ignore state and serial deps only when counting candidates, never in NGSPICE.
View as bytes so signed zeros are distinct. No fuzzy or voltage bin matching."""
from pathlib import Path as P
import tarfile,re,hashlib,sys,struct,csv,io,json,math,collections as co
import numpy as np
def load(path):
 with tarfile.open(path,'r:gz')as z:
  files={P(e.name).name:z.extractfile(e).read()for e in z if '--kf/'in e.name and (e.name.endswith('.bin')or e.name in ('result.json','check.json')or e.name.endswith('/result.json'))}
  ref={P(e.name).name:z.extractfile(e).read()for e in z if '--stock/'in e.name and e.name.endswith('_tran.out')}
  out={P(e.name).name:z.extractfile(e).read()for e in z if '--kf/'in e.name and e.name.endswith('_tran.out')}
  assert len(ref)==100 and ref==out
  rec=json.loads(files.pop('result.json'))['runs']
  assert len(rec)==100 and all(x['checked_points']==x['points']and x['accepted_eta']<1.e-10 for x in rec)
  for x in rec:
   b=files.pop('bias_%d.bin'%x['share_stream'])
   n,p,k=struct.unpack('<iii',b[:12]);assert(n,p,k)==(46,48,238)
   fixed=np.frombuffer(b,dtype='<f8',count=n*k,offset=12).reshape(n,k)
   body=np.frombuffer(b,dtype=[('dc','<i4'),('phase','<i4'),('order','<i4'),('n','<i4'),('q','<f8',(3,3,16))],offset=12+n*k*8)
   assert np.all(body['n']==n)
   vals=body['q'].transpose(0,1,3,2).reshape((-1,48,3))[:,:n,:]
   assert np.isfinite(vals).all()
   yield x['idx'],fixed,body['dc'],vals
def counts(a):
 b=np.ascontiguousarray(a);blob=b.view(np.dtype(('V',b.shape[-1]*8))).ravel()
 return len(np.unique(blob))
def write(d,rows):
 with P('proof/field_'+d+'.csv').open('w',encoding='utf8',newline='')as f:
  t=csv.DictWriter(f,list(rows[0]));t.writeheader();t.writerows(rows)
def main(name):
 data=list(load(P(name)));print(len(data),sum(len(t[2])for t in data),flush=True)
 f=np.stack([x[1]for x in data])
 keys=np.ascontiguousarray(f).view('V1904').reshape(-1)
 u,inv,mult=np.unique(keys,return_inverse=True,return_counts=True)
 print('fixed distinct',len(u),'total',len(keys),'max copies',max(mult),flush=True)
 fp_rows=inv.reshape(100,46)
 if '--dedup'in sys.argv:
  _,keep=np.unique(fp_rows,axis=0,return_index=True)
  keep=sorted(keep)
  print('fixed rows kept',len(keep),flush=True)
  data=[data[i]for i in keep];ids=fp_rows[keep]
 else:ids=fp_rows
 stats=[]
 fields=[]
 for k in range(f.shape[-1]):
  a=f[:,:,k]
  fields.append(dict(index=k,count=len(np.unique(a.view('u8'))),minimum=a.min(),maximum=a.max(),distinct_by_device=max(len(np.unique(a[:,j].view('u8')))for j in range(46)),zeros=int(np.sum(a==0))))
 write('fixed',fields)
 for mode in (1,0):
  pools=co.defaultdict(list)
  for j,(_,a,dc,v)in enumerate(data):
   volt=v[dc==mode]
   for i,s in enumerate(ids[j]):
    pools[int(s)].append((j,i,volt[:,i,:]))
  for name,op in [('IV',lambda q:q),('Vbs',lambda q:q[:,2:]),('Vbd',lambda q:(q[:,2]-q[:,1])[:,None]),('Vgs',lambda q:q[:,0:1])]:
   total=local=own=all_=prev=zero=0
   for slices in pools.values():
    regions=co.defaultdict(list)
    for j,i,t in slices:
     a=np.ascontiguousarray(op(t));regions[j].append(a)
     h=a.view('u8')
     prev+=np.all(h[1:]==h[:-1],axis=-1).sum()
     total+=len(a);zero+=np.all(a==0,axis=1).sum()
     local+=counts(a)
    all_cases=[]
    for group in regions.values():
     all_cases.append(a:=np.concatenate(group)if len(group)>1 else group[0])
     own+=counts(a)if len(group)>1 else counts(group[0])
    all_+=counts(np.concatenate(all_cases))if len(all_cases)>1 else counts(all_cases[0])
   r=dict(phase='dc'if mode else 'tran',key=name,events=total,zero=int(zero),
      identical_prior=int(prev),duplicate_same_device=total-local,extra_same_case=local-own,extra_other_case=own-all_,remaining_unique=all_,
      max_reuse_fraction=(total-all_)/total,other_case_fraction=(own-all_)/total)
   stats.append(r);print(r['phase'],name,total,round(r['max_reuse_fraction'],5),round(r['other_case_fraction'],5),flush=True)
 write('distinct'if '--dedup'in sys.argv else 'reuse',stats)
if __name__=='__main__':main(sys.argv[1])
