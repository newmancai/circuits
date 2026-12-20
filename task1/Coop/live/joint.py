"""Budgeted end-to-end comparison with nonpolling waitpid and asynchronous startup."""
import sys,threading,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
body=Path('live/experiment.py').read_text().split('def main():',1)[0]
def edit(a,b):
 global body
 assert body.count(a)==1,a
 body=body.replace(a,b)
edit('stderr=sp.STDOUT,timeout=300)','stderr=sp.STDOUT)')
edit("prefix='slots-',dir=out","prefix='h2live-',dir=('/dev/shm' if os.access('/dev/shm',os.W_OK) else out)")
edit("broker='broker'", "broker='service',budget=8,sleeping=True,concurrent=True")
edit("instance=f'{scene}--", "instance=f'{scene}--b{budget}s{int(sleeping)}j{int(concurrent)}-")
edit(''' if clients+cards>len(cores):raise RuntimeError((clients,cards,cores))
 cpu=cores[:clients];control=cores[-cards:] if cards else []''',''' assert len(cores)>=budget>cards
 poolcpus=cores[:budget-cards]
 mask=','.join(str(v)for v in poolcpus)
 cpu=[mask for _ in range(clients)] if clients>len(poolcpus) else poolcpus[:clients]
 control=cores[budget-cards:budget] if cards else []''')
edit("  if cards:local['H2_SLOT']=str(Path(tmp)/str(i))",'''  if cards:
   local['H2_SLOT']=str(Path(tmp)/str(i))
   local['H2_READY']=str(Path(tmp)/'online')
   if sleeping:local['H2_SLEEP']='1'
   if broker=='online':local['H2_INPUT']=str(Path(tmp)/'current')''')
edit(' proc=None;gpuinfo=\'\'',r''' proc=None;gpuinfo='';ready=0
 def reader():
  nonlocal gpuinfo,ready
  for line in proc.stdout:
   gpuinfo+=line
   if line.strip()=='READY':ready=ns()''')
edit('''    while True:
     line=proc.stdout.readline();gpuinfo+=line
     if not line:raise RuntimeError(('broker setup',gpuinfo))
     if line.strip()=='READY':break''','''    readerThread=threading.Thread(target=reader)
    readerThread.start()
    if not concurrent:
     while not ready:
      if proc.poll() is not None:raise RuntimeError(gpuinfo)
      time.sleep(0.0001)''')
edit('''     try:gpuinfo+=proc.communicate('\\n',timeout=60)[0]
     except sp.TimeoutExpired:proc.kill();proc.wait();raise''','''     proc.stdin.write('\\n');proc.stdin.flush();proc.stdin.close();proc.wait()
    readerThread.join()''')
edit('   total_ms=(stop-before)*1e-6','''   budget=budget,cpupool=poolcpus,sleeping=int(sleeping),concurrent=int(concurrent),service=broker,
   ready_ms=(ready-before)*1e-6 if cards else 0.,total_ms=(stop-before)*1e-6''')
edit("   plan_sha=sha(plan) if cards else None","   plan_sha=sha(plan) if cards and broker!='online' else None")
edit("'rejected','rpc_us'","'rejected','init_wait_us','rpc_us'")
exec(compile(body,'original-ngspice-runner','exec'))
def experiments(mode,scene):
 def job(n,c,g=0,budget=8,rep=0,sleeping=True,concurrent=True,broker='service',depth=4,policy='queue'):
  return (scene,n,c,g,0 if g else -1,depth if g else 0,rep,policy,broker,budget,sleeping,concurrent)
 if mode=='pilot':
  return [job(4,4),job(4,4,4,sleeping=False),job(4,4,4),job(4,4,2),job(4,4,1)]
 if mode=='budget':
  return [job(16,8),job(16,16)]+[job(16,16,g)for g in (1,2,4)]
 raise ValueError(mode)
if __name__=='__main__':
 for scene in sys.argv[4:]:
  for j in experiments(mode,scene):run(*j)
 print('FINISHED')
