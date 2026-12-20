"""One full native parser invocation and N independent SPICE simulations.
Measurements start before reading .data and end after the last waveform
file, the last child, and the snapshot process. Validation follows timing."""
from pathlib import Path
import sys,os,random,subprocess as sp,json,re,socket,statistics,time,hashlib
sys.path.insert(0,str(Path('sweep').resolve()))
sys.path.insert(0,str(Path('reuse').resolve()))
from plan import prepare
import common as c
from waves import export
from common import parse,sha,check
ns=time.perf_counter_ns
native=c.run
def times(dest,x):
 text=(dest/f"test_{x['idx']:03d}.log").read_text(errors='replace')
 x.update(parse(text))
 for k,l in [('Total iterations','total_iters'),('Transient iterations','tran_iters'),(r'Total analysis time \(seconds\)','analysis_s'),('Netlist loading time','load_s'),('Subckt and Param expansion time','expand_s'),('Netlist parsing time','parse_s')]:
  m=re.search('^'+k+r' = ([-+e0-9.]+)',text,re.M)
  if m:x[l]=float(m[1])
 assert x['row']==x['idx'] and x['n']==126 and x['nz']==758
 x['row']=int(x['row']);x['slot']=int(x['slot'])
 x['guess']=int(x.get('warm',0))
 if x['retried']:x['attempt']=parse((dest/f"test_{x['idx']:03d}.failed.log").read_text(errors='replace'))
def batch(d,backend='front',clients=16,n=100,binpath='fsnap1/client',extra=None,root='publicsrc/task2',**kw):
 if backend!='front':
  return native(d,backend=backend,clients=clients,n=n,binpath=binpath,extra=extra,root=root,**kw)
 dest=Path(d).resolve();dest.mkdir(parents=True)
 r=Path(root).resolve()
 cores=sorted(os.sched_getaffinity(0))
 exe=Path(binpath).resolve()
 env={k:v for k,v in os.environ.items()if not k.startswith(('H2_','SPICE_'))}
 env.update(OMP_NUM_THREADS='1',FRONT_THREADS='1',OPENBLAS_NUM_THREADS='1',H2_FIRST=str(cores[0]),
            H2_BUDGET=str(len(cores)),H2_SHARED='1',H2_BIND_IN='input.plan',
            H2_CASES=str(n),H2_CLIENTS=str(clients))
 if extra:env.update(extra)
 data=dict(backend=backend,clients=clients,cards=0,n=n,route='dynamic',timing='all',comments='brace',
           extra=extra,cores=cores,host=socket.gethostname(),exe=exe.name,exe_sha=sha(exe),service=None,service_sha=None)
 runs=[];last=0
 begin=ns()
 rows=prepare(r,dest)
 prepared=ns()
 with (dest/'master.log').open('wb')as log:
  p=sp.Popen([str(exe),'-n','-b','-r','first.raw','001.sp'],cwd=dest,env=env,stdout=sp.PIPE,stderr=sp.STDOUT)
  exceptions=[]
  for line in p.stdout:
   log.write(line)
   if not line.startswith(b'FCASE '):continue
   j,slot,rc,retry,start,stop,first=map(int,line.split()[1:])
   name=f'test_{j:03d}';last=max(last,stop)
   if rc:exceptions.append((name,rc));continue
   try:
    b,h,m=export((dest/(name+'.raw')).read_bytes())
    (dest/(name+'_tran.out')).write_bytes(b)
   except Exception as e:
    exceptions.append((name,str(e)));continue
   end=ns()
   runs.append(dict(idx=j,row=j,slot=slot,hash=h,points=m,arrival_ms=0.,start_ms=(start-begin)*1e-6,
        queue_ms=(start-begin)*1e-6,ng_ms=(stop-start)*1e-6,end_ms=(end-begin)*1e-6,
        response_ms=(end-begin)*1e-6,retried=bool(retry),failed_ms=(first-start)*1e-6 if retry else 0.,
        collected_ms=(end-stop)*1e-6,child_done_ms=(stop-begin)*1e-6))
  rc=p.wait()
 done=ns()
 if rc or exceptions or len(runs)!=n:
  raise RuntimeError((rc,len(runs),exceptions[:3],(dest/'master.log').read_text(errors='replace')[-600:]))
 runs.sort(key=lambda j:j['idx'])
 assert [j['idx'] for j in runs]==list(range(1,n+1)) and all(j['queue_ms']>=0 for j in runs)
 for x in runs:times(dest,x)
 data.update(prep_ms=(prepared-begin)*1e-6,wall_ms=(end-begin)*1e-6,teardown_ms=(done-end)*1e-6,
             full_ms=(done-begin)*1e-6,parsed_ms=min(j['start_ms']for j in runs),
             raw_done_ms=(last-begin)*1e-6,plan=sha(dest/'input.plan'),runs=runs)
 (dest/'result.json').write_text(json.dumps(data))
 print(dest.name,'wall %.2f full %.2f prep %.2f parse %.2f'%(data['wall_ms'],data['full_ms'],data['prep_ms'],data['parsed_ms']),flush=True)
 return data
def jobs(mode,v):
 l=[];rng=random.Random(7041)
 def add(k,n=100,clients=16,vec=2,pred=1,guide=1,one=0,**extra):
  p=dict(H2_VECTOR=str(vec),H2_ONE=str(one),**extra)
  if pred:p['H2_PREDICT']='anchor'
  if guide:p['H2_TRANSFER']=str(guide)
  if vec:p.setdefault('H2_BEGIN','2')
  l.append((k,dict(clients=clients,n=n,binpath=v+'/client',extra=p)))
 if mode=='probe':
  add('unit',4,1,0,0,0)
  add('native',vec=0,pred=0,guide=0)
  add('warm',vec=0,guide=0)
  add('simd',guide=0)
  add('guided')
  add('onedc',one=1)
 elif mode=='full':
  for rep in range(7):
   pack=list('abcdefgh');rng.shuffle(pack)
   for k in pack:
    if k=='a':l.append(('stock',dict(backend='klu',clients=16,n=100,binpath='ngonline/orig')))
    if k=='b':l.append(('pre',dict(backend='stats',clients=16,n=100,binpath='vmos6/client',extra=dict(H2_VECTOR='2',H2_BEGIN='2',H2_PREDICT='anchor',H2_TRANSFER='1'))))
    if k=='c':add('native',vec=0,pred=0,guide=0)
    if k=='d':add('warm',vec=0,guide=0)
    if k=='e':add('simd',guide=0)
    if k=='f':add('guided')
    if k=='g':add('onedc',one=1)
    if k=='h':add('onesimd',one=1,guide=0)
 else:raise ValueError(mode)
 return l
if __name__=='__main__':
 c.run=batch
 targets=jobs(sys.argv[2],sys.argv[3])
 c.run_trials(sys.argv[1],targets)
 d=Path(sys.argv[1])
 if sys.argv[2]=='full':
  def hashed(f):return [(x['row'],x['hash'],x['points'])for x in json.loads(f.read_text())['runs']]
  ref=hashed(next(d.glob('*--stock/result.json')))
  for k in ('stock','native'):
   for path in d.glob('*--'+k+'/result.json'):
    a=hashed(path)
    if a!=ref:raise AssertionError((path,[i+1 for i,(x,y) in enumerate(zip(a,ref))if x!=y]))
  print('CHECKED baseline vs unaccelerated fork, all rows and timestamps exact')
