"""Original Datasweep -> stock ngspice jobs, online scheduling, inclusive clocks.
No waveform, reference or previously computed numerical data is read by run().
"""
import os,re,hashlib,sys,json,subprocess as sp,concurrent.futures as cf,tempfile,threading,time,socket,queue
from pathlib import Path
from expand import load,lib,instantiate
from waves import export,verify
ns=time.perf_counter_ns
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def parse(s):
 out={}
 for line in s.splitlines():
  if line.startswith(('H2STATS ','SWEEPOP ')):
   out.update({k:float(v)for k,v in re.findall(r'(\w+)=([0-9.e+-]+)',line)})
  if line.startswith('H2DEV '):
   m=re.search(r'name=(\w+) calls=(\d+) us=([.e0-9+-]+)',line)
   if m:out[m[1]+'_us']=float(m[3])
 return out
def run(d,backend='klu',clients=16,cards=0,n=100,route='dynamic',timing='all',comments='brace',opts='',service='ngonline/online',binpath='',extra=None,loops=1,root='publicsrc/task2'):
 dest=Path(d).resolve();dest.mkdir(parents=True,exist_ok=False)
 r=Path(root).resolve()
 cores=sorted(os.sched_getaffinity(0))
 assert cores==list(range(cores[0],cores[0]+len(cores))) and clients>=1 and cards<=len(cores)
 exe=Path(binpath or {'klu':'ngonline/orig','sparse':'ngonline/orig','meter':'ngmeter/coupled','gpu':'ngonline/coupled','stats':'ngonline/coupled'}[backend]).resolve()
 svc=Path(service).resolve()
 env={k:v for k,v in os.environ.items()if not k.startswith(('H2_','SPICE_'))}
 env.update(OMP_NUM_THREADS='1',FRONT_THREADS='1',OPENBLAS_NUM_THREADS='1',H2_FIRST=str(cores[0]),H2_BUDGET=str(len(cores)),H2_SHARED='1')
 if extra:env.update(extra)
 gpu=env['CUDA_VISIBLE_DEVICES'].split(',')[:cards] if cards else []
 if cards:
  assert cards==len(set(gpu)) and clients>=cards
  env['CUDA_VISIBLE_DEVICES']=','.join(gpu)
  if sp.check_output(['nvidia-smi','-i',env['CUDA_VISIBLE_DEVICES'],'--query-compute-apps=pid','--format=csv,noheader']).strip():raise RuntimeError('device occupied')
 assert route in ('static','dynamic','local','greedy') and timing in ('all','stagger','burst','mixed')
 result=dict(backend=backend,clients=clients,cards=cards,n=n,loops=loops,route=route,timing=timing,comments=comments,opts=opts,extra=extra,cores=cores,devices=gpu,host=socket.gethostname(),exe=exe.name,exe_sha=sha(exe),service=svc.name if cards else None,service_sha=sha(svc)if cards else None)
 def arrive(j):
  if timing=='all':return 0.
  if timing=='burst':return (j//20)*65.
  if timing=='mixed':return j//24*60.+(j%24)*0.5
  return j*2.5
 tasks=[(j,j%n+1,arrive(j))for j in range(n*loops)]
 assert n in (1,4,8,16,20,100)
 proc=None;ready=0
 begin=ns()
 with tempfile.TemporaryDirectory(dir='/dev/shm',prefix='solver-') as tmp:
  start=ns()
  if cards:
   env.update(H2_ROUTE=route)
   f=(dest/'broker.log').open('w')
   proc=sp.Popen([str(svc),'online-only',tmp,str(cards),str(clients),'0',str(cores[0]),'4'],stdin=sp.PIPE,env=env,stdout=f,stderr=sp.STDOUT)
  try:
   a,params,rows,z=load(r)
   if comments=='brace':a=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
   if opts:z='\n.options '+opts+'\n'+z
   (dest/lib).write_bytes((r/lib).read_bytes())
   pattern=instantiate(a,params,['@SWEEP@']*len(params),z,backend!='sparse')
   atoms=pattern.split(b'@SWEEP@');assert len(atoms)==len(params)+1
   for i,row in enumerate(rows[:n],1):
    (dest/f'{i:03d}.sp').write_bytes(atoms[0]+b''.join(v.encode()+u for v,u in zip(row,atoms[1:])))
   prepared=ns()
   q=queue.SimpleQueue()
   for job in tasks:q.put(job)
   def worker(k):
    out=[];local=dict(env)
    if cards:
     local.update(H2_SLOT=str(Path(tmp)/str(k)),H2_READY=str(Path(tmp)/'online'),H2_INPUT=str(Path(tmp)/'current'))
     if not env.get('H2_SPIN'):local['H2_SLEEP']='1'
    todo=iter(tasks[k::clients])
    while True:
     try:j,i,target=q.get_nowait() if route!='static' else next(todo)
     except (StopIteration,queue.Empty):return out
     key=f'test_{j+1:03d}'
     if backend=='meter' and j<4:local['H2_PLAN']=str(dest/(key+'.plan'))
     elif 'H2_PLAN'in local:del local['H2_PLAN']
     wait=target-(ns()-begin)*1.e-6
     if wait>0:time.sleep(wait*.001)
     choice=0
     if env.get('H2_PREDICT'):
      local['H2_PUBLISH']=str(Path(tmp)/f'op{j}')
      local.pop('H2_GUESS',None)
      if j:
       mode=env['H2_PREDICT']
       if mode=='nearest':
        ids=[int(f.name[2:]) for f in Path(tmp).glob('op*') if f.name[2:].isdigit()]
        if ids:
         def diff(h):
          return sum(((float(x)-float(y))/(abs(float(x))+abs(float(y))+1e-30))**2 for x,y in zip(rows[h%n],rows[i-1]))
         choice=min(sorted(ids),key=diff)+1
       elif mode=='chain':
        if out:choice=out[-1]['idx']
       else:choice=1
       if choice:local['H2_GUESS']=str(Path(tmp)/f'op{choice-1}')
     if 'H2_GUESS'in local or cards:local['H2_WATCH']='1'
     else:local.pop('H2_WATCH',None)
     t=ns();retried=False
     with (dest/(key+'.log')).open('wb') as log:
      line=[str(exe),'-n','-b','-r',key+'.raw',f'{i:03d}.sp']
      p=sp.run(line,cwd=dest,env=local,stdout=log,stderr=sp.STDOUT)
     if p.returncode in (1,97) and 'H2_WATCH'in local:
      retried=True
      cold={k:v for k,v in local.items() if k not in ('H2_GUESS','H2_WATCH','H2_SLOT','H2_INPUT','H2_READY','H2_MOS')}
      (dest/(key+'.log')).rename(dest/(key+'.failed.log'))
      with (dest/(key+'.log')).open('wb') as log:
       p=sp.run(line,cwd=dest,env=cold,stdout=log,stderr=sp.STDOUT)
     end=ns()
     if p.returncode:raise RuntimeError((key,p.returncode,(dest/(key+'.log')).read_text(errors='replace')[-480:]))
     b,h,m=export((dest/(key+'.raw')).read_bytes())
     (dest/(key+'_tran.out')).write_bytes(b)
     stop=ns()
     out.append(dict(idx=j+1,row=i,slot=k,hash=h,points=m,arrival_ms=target,start_ms=(t-begin)*1e-6,queue_ms=(t-begin)*1e-6-target,ng_ms=(end-t)*1e-6,end_ms=(stop-begin)*1e-6,response_ms=(stop-begin)*1e-6-target))
     out[-1].update(guess=choice,retried=retried)
   with cf.ThreadPoolExecutor(max_workers=clients)as pool:
    futs=[pool.submit(worker,k)for k in range(clients)]
    runs=sorted([j for ftr in futs for j in ftr.result()],key=lambda x:x['idx'])
   end=ns()
  finally:
   if proc:
    if proc.poll()is None:
     proc.stdin.write(b'\n');proc.stdin.close()
     try:proc.wait(timeout=30)
     except sp.TimeoutExpired:proc.kill();proc.wait();raise
    f.close()
    if proc.returncode:raise RuntimeError((proc.returncode,(dest/'broker.log').read_text()[-450:]))
 stop=ns()
 assert [v['idx']for v in runs]==list(range(1,len(tasks)+1))
 for v in runs:
  v.update(parse((dest/f"test_{v['idx']:03d}.log").read_text(errors='replace')))
  if 'warm'in v and v['warm']==0:v['guess']=0
  if v['retried']:v['attempt']=parse((dest/f"test_{v['idx']:03d}.failed.log").read_text(errors='replace'))
 result.update(prep_ms=(prepared-begin)*1e-6,wall_ms=(end-begin)*1e-6,teardown_ms=(stop-end)*1e-6,full_ms=(stop-begin)*1e-6,runs=runs)
 (dest/'result.json').write_text(json.dumps(result))
 print(dest.name,'wall %.2f full %.2f prep %.2f'%(result['wall_ms'],result['full_ms'],result['prep_ms']),'jobs',len(runs),'GPU',sum(v.get('gpu',0)for v in runs),'fallback',sum(v.get('fallback',0)for v in runs),flush=True)
 return result
def check(dest,cache):
 dest=Path(dest)
 data=json.loads((dest/'result.json').read_text())
 out=[]
 for v in data['runs']:
  name=dest/f"test_{v['idx']:03d}_tran.out"
  key=(v['row'],sha(name))
  if key not in cache:cache[key]=verify(v['row'],name)
  out.append(dict(idx=v['idx'],row=v['row'],output=key[1],**cache[key]))
 (dest/'check.json').write_text(json.dumps(out))
 print(dest.name,'verified',len(out),'script',sum(a['official']for a in out),'MAE',sum(a['accuracy']for a in out),'max %.6f'%(max(a['mae']for a in out)),'unique',len(cache),flush=True)
if __name__=='__main__':
 d=Path(sys.argv[1])
 mode=sys.argv[2]
 if mode=='base':
  for name,k,c,comments in [('meter','meter',8,'brace'),('raw','klu',16,'plain'),('brace','klu',16,'brace'),('sparse','sparse',16,'brace'),('serial','klu',1,'brace'),('stock','sparse',1,'brace'),('half','klu',8,'brace'),('wide','klu',32,'brace')]:
   run(d/name,k,c,comments=comments)
 elif mode=='check':
  cache={}
  for p in sorted(d.glob('*/result.json')):check(p.parent,cache)
 elif mode=='smoke':
  for n in (1,2,4):
   for route in ('static','dynamic'):run(d/f'{route}{n}','gpu',8,n,8,route)
 else:raise ValueError(mode)
 print('FINISHED')
