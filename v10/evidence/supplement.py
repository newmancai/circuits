"""Account for incomplete stock batches without counting them as completed runs."""
from task2 import *
from variations import get
def main(tag='blind16',extra='missing1',stem='ng_blind'):
 rows=[];problems=[]
 for h in nodes:
  q=P(h+'-'+extra+'.tgz')
  s=get(P(h+'-'+tag+'.tgz'));a=index(q)
  with tarfile.open(q)as z:
   b=json.load(z.extractfile('pinfail/supplement.json'));seed=b['meta']['seed']
   old=[k for k in s if k.endswith('/derived.json')and json.loads(s[k])['seed']==seed]
   assert len(old)==1 and json.loads(s[old[0]])==b['meta']
   prefix=old[0].split('/')[0]+'/000--baseline'
   assert len(b['unsolved'])==1 and sorted(b['completed']+b['unsolved'])==list(range(1,101))
   bad=b['unsolved'][0]
   code=prefix+'/test_%03d.log'%bad
   fail=None
   for name in ['baseline']+list(b['failed_attempts']):
    f=code if name=='baseline' else 'pinfail/unpaired--'+name+'/test_001.log'
    log=z.extractfile(f).read().decode(errors='ignore')
    row=re.search(r'Timestep too small; time = (.*), timestep = ([^:]+): trouble with node "(.*)"',log)
    assert row and 'aborted' in log
    fail=fail or row.groups()
    assert row.groups()==fail
    problems.append(dict(node=h,seed=seed,case=bad,name=name,time_s=float(row[1]),dt_s=float(row[2]),node_name=row[3],error='timestep_too_small',archive=digest(q)))
   for k,values in b['candidates'].items():
    d=a['pinfail/paired--'+k]
    v=json.loads(d['result.json'])
    assert len(v['runs'])==len(b['completed'])==len(values)
    for j,(r,x,i) in enumerate(zip(v['runs'],values,b['completed']),1):
     orig=s[prefix+'/'+rkey(i)];new=d[rkey(j)]
     assert x['job']==r['idx']==j and i==x['idx']and sha(new)==x['hash'] and sha(orig)==x['reference']
     assert r['accepted_eta']<=1.e-10 and r['no_solve']==0 and r['checked_points']==r['points']
     w=np.asarray(text(new),dtype='<f8');assert r['hash']==sha(w.T.tobytes())
     m=measures(np.asarray(text(orig)),w)
     assert abs(m[0]-x['mae'])<1.e-10 and abs(m[3]-x['uniform_mae'])<1.e-10
     rows.append(dict(node=h,seed=seed,idx=i,method=k,exact=int(orig==new),
       passed=int(m[0]<.001 and m[1]>.9 and m[3]<.001 and m[4]>.9),
       mae_mV=m[0]*1000,uniform_mV=m[3]*1000,source=x['reference'],output=x['hash']))
 out(stem+'_recovered',rows);out(stem+'_failures',problems)
 for method in set(x['method']for x in rows):
  r=[x for x in rows if x['method']==method]
  assert len(r)==198
  print(method,'paired per node',len(r)//2,'both nodes combined',sum(x['exact'] for x in r),sum(x['passed'] for x in r))
if __name__=='__main__':main(*sys.argv[1:])
