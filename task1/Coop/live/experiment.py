"""Closed-loop ngspice experiment. Services are local to this node."""
import os,time,subprocess as sp,re,json,hashlib,random,socket,sys,tempfile,concurrent.futures as cf,shutil,queue
from pathlib import Path
from compare import binary,compare
base=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(exist_ok=True)
mode=sys.argv[3]
dirs={'adder':'examples/mos','ro17':'examples/mos','c432':'examples/klu/Circuits/85/c432'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def ns():return time.monotonic_ns()
def make(scene,k):
 c=scene.split('-')[0]
 text=(base/'decks'/c/f'{k:03d}.cir').read_bytes()
 if scene=='c432-wide':text=text.replace(b'.tran 1ps 32ps',b'.tran 10ps 2.6ns')
 if scene=='c432-long':text=text.replace(b'.tran 1ps 32ps',b'.tran 10ps 6.1ns')
 if scene=='ro17-long':text=text.replace(b'.tran .1ns 4ns uic',b'.tran .1ns 20ns uic')
 if scene=='adder-long':text=text.replace(b'.tran 500p 15ns',b'.tran 500p 80ns')
 if scene=='c432-switch':
  text=text.replace(b'.tran 1ps 32ps',b'.tran 10ps 3.2ns')
  def edge(m):
   i=int(m[1]);delay=130*(i%7);length=300+70*(i%9)
   return m[0].split(b'pulse(')[0]+f'pulse(0 1.8 {delay}p 50p 50p {length}p 1.8n)'.encode()
  text=re.sub(rb'(?m)^V([0-9]+)[^\n]*pulse\(0 1 0p 200p 100p 1n 2n\)',edge,text)
  assert b'pulse(0 1.8 ' in text
 f=out/f'{scene}-{k:03d}.cir'
 if f.exists():assert f.read_bytes()==text
 else:f.write_bytes(text)
 return f
def run(scene,amount,clients,cards,engine,depth,rep,policy='queue',broker='broker'):
 family=scene.split('-')[0]
 instance=f'{scene}--n{amount}-c{clients}-g{cards}-a{engine}-d{depth}-{policy}-{broker}-{rep}'
 folder=out/instance;folder.mkdir(exist_ok=True)
 reference=out/('reference-'+scene)
 reference.mkdir(exist_ok=True)
 if (folder/'result.json').exists():return
 cores=sorted(os.sched_getaffinity(0))
 if clients+cards>len(cores):raise RuntimeError((clients,cards,cores))
 cpu=cores[:clients];control=cores[-cards:] if cards else []
 if cards:assert all(x==control[0]+i for i,x in enumerate(control))
 decks=[make(scene,i) for i in range(amount)]
 plan=base/(family+'.plan')
 exe=base/('orig' if engine==-1 else 'coupled')
 cwd=base/'ngspice-47'/dirs[family]
 env={k:v for k,v in os.environ.items() if not k.startswith(('H2_','SPICE_'))}
 env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
 if cards:
  devices=env['CUDA_VISIBLE_DEVICES'].split(',')[:cards]
  assert len(set(devices))==cards
  env['CUDA_VISIBLE_DEVICES']=','.join(devices)
  if sp.check_output(['nvidia-smi','-i',env['CUDA_VISIBLE_DEVICES'],'--query-compute-apps=pid','--format=csv,noheader']).strip():raise RuntimeError('GPU occupied')
 work=queue.Queue()
 for k in range(amount):work.put(k)
 proc=None;gpuinfo=''
 def worker(i):
  local=dict(env)
  if cards:local['H2_SLOT']=str(Path(tmp)/str(i))
  performed=[]
  while True:
   try:
    if policy=='queue':k=work.get_nowait()
    else:
     k=i+len(performed)*clients
     if k>=amount:break
   except queue.Empty:break
   t=ns()
   with (folder/f'{k}.log').open('wb') as log:
    pr=sp.run(['taskset','-c',str(cpu[i]),str(exe),'-n','-b','-r',str(folder/f'{k}.raw'),str(decks[k])],
              cwd=cwd,env=local,stdout=log,stderr=sp.STDOUT,timeout=300)
   stop=ns()
   if pr.returncode:raise RuntimeError((instance,k,pr.returncode,(folder/f'{k}.log').read_text(errors='replace')[-1000:]))
   performed.append(dict(worker=i,index=k,gpu=i%cards if cards else None,start=(t-launch)*1e-6,ms=(stop-t)*1e-6))
  return performed
 with tempfile.TemporaryDirectory(prefix='slots-',dir=out) as tmp:
  before=ns()
  try:
   if cards:
    proc=sp.Popen([str(base/broker),str(plan),tmp,str(cards),str(clients),str(engine),str(control[0]),str(depth)],
       env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
    while True:
     line=proc.stdout.readline();gpuinfo+=line
     if not line:raise RuntimeError(('broker setup',gpuinfo))
     if line.strip()=='READY':break
   launch=ns()
   with cf.ThreadPoolExecutor(max_workers=clients) as pool:
    done=[j for f in pool.map(worker,range(clients)) for j in f]
   finish=ns()
  finally:
   if proc:
    if proc.poll() is None:
     try:gpuinfo+=proc.communicate('\n',timeout=60)[0]
     except sp.TimeoutExpired:proc.kill();proc.wait();raise
    (folder/'broker.log').write_text(gpuinfo)
   stop=ns()
 if cards:assert proc.returncode==0 and 'FINISHED' in gpuinfo
 done.sort(key=lambda v:v['index']);assert [item['index']for item in done]==list(range(amount))
 for item in done:
  k=item['index'];raw=folder/f'{k}.raw';ref=reference/f'{k}.raw'
  log=(folder/f'{k}.log').read_bytes()
  assert b'aborted' not in log.lower() and raw.is_file()
  if not ref.exists():
   assert engine==-1;shutil.copyfile(raw,ref)
  item.update(compare(binary(ref.read_bytes()),binary(raw.read_bytes())))
  item['deck_sha']=sha(decks[k])
  item['raw_sha']=sha(raw)
  if engine!=-1:
   mark=re.findall(rb'(?m)^H2STATS (.*)$',log);assert len(mark)==1
   stats={k:float(v) for k,v in (s.split('=')for s in mark[0].decode().split())}
   item['stats']=stats
   if cards:assert stats['gpu']+stats['fallback']+stats['skipped']+stats['reorders']==stats['solves']
 result=dict(instance=instance,scene=scene,clients=clients,cards=cards,engine=engine,rep=rep,depth=depth,policy=policy,
   cases=amount,main_ms=(finish-launch)*1e-6,start_ms=(launch-before)*1e-6,drain_ms=(stop-finish)*1e-6,
   total_ms=(stop-before)*1e-6,node=socket.gethostname(),cpus=cpu,ctrl=control,devices=env['CUDA_VISIBLE_DEVICES'] if cards else '',
   valid=sum(e['passed'] for e in done),binary=sum(e['identical'] for e in done),runs=done,broker=gpuinfo,exe_sha=sha(exe),
   plan_sha=sha(plan) if cards else None,server_sha=sha(base/broker) if cards else None)
 for field in ['gpu','fallback','skipped','solves','reorders','steps','rejected','rpc_us','factor_us','solve_us','load_us','ni_us']:
  result[field]=sum(v.get('stats',{}).get(field,0)for v in done)
 if cards:
  assert result['gpu']+result['fallback']==sum(map(int,re.findall(r'requests=(\d+)',gpuinfo)))
  assert result['fallback']==sum(map(int,re.findall(r'fallback=(\d+)',gpuinfo)))
 (folder/'result.json').write_text(json.dumps(result,indent=1))
 print(instance,'time=%.4f total=%.4f ok=%d/%d exact=%d gpu=%d fallback=%d skipped=%d mae=%.4g corr=%.6g'%(
  result['main_ms'],result['total_ms'],result['valid'],amount,result['binary'],result['gpu'],result['fallback'],result['skipped'],max(v['mae']for v in done),min(v['corr']for v in done)),flush=True)
def main():
 for scene in sys.argv[4:] or ['adder','ro17','c432-wide']:
  if mode=='cpu':
   for threads in [1,4,8]:run(scene,8,threads,0,-1,0,0)
   run(scene,8,8,0,-2,0,0)
  elif mode=='test':
   run(scene,4,4,0,-1,0,0)
   run(scene,4,4,0,-2,0,0)
   for kind in [0,1,2]:run(scene,4,4,1,kind,4,0)
   for count in [2,4]:run(scene,4,4,count,1 if scene.startswith('c432') else 2,4,0)
  elif mode=='reference':
   run(scene,8,8,0,-1,0,0)
   run(scene,8,8,0,-2,0,0)
  else:raise ValueError(mode)
 print('FINISHED')
if __name__=='__main__':main()
