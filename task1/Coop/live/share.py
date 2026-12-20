"""End-to-end experiments with no precomputed topology or numerical seed.
Budget counts the entire benchmark including GPU dispatch, parser and clients."""
import os,sys,random,socket,threading
from pathlib import Path
src=Path('live/joint.py').read_text().split("exec(compile(body")[0]
exec(compile(src,"budgeted-runner","exec"))
edit("broker='service',budget=8,sleeping=True,concurrent=True","broker='online',budget=8,sleeping=True,concurrent=True,shared=True")
edit("instance=f'{scene}--b{budget}","instance=f'{scene}--m{int(shared)}b{budget}")
edit(' assert len(cores)>=budget>cards',' assert len(cores)==budget and 0<=cards<=budget and (shared or cards<budget)')
edit(' poolcpus=cores[:budget-cards]'," poolcpus=cores if shared else cores[:budget-cards]")
edit(" if cards:\n  devices=",''' if cards:
  env.update(H2_FIRST=str(cores[0]),H2_BUDGET=str(budget))
  if shared:env["H2_SHARED"]="1"
  devices=''')
edit("   budget=budget,cpupool=poolcpus,", "   budget=budget,shared=int(shared),cpupool=poolcpus,")
edit("str(base/broker),str(plan),tmp", "str(base/broker),'online-only',tmp")
edit("  assert result['gpu']+result['fallback']==",'''  assert gpuinfo.count("source=active_simulation")==cards
  assert result['gpu']+result['fallback']==''')
exec(compile(body,'online-ngspice-runner','exec'))
def experiments(scene,mode):
 budget=len(os.sched_getaffinity(0))
 cases=[]
 def push(n,c,g=0,rep=0,shared=True,policy='queue'):
  cases.append((scene,n,c,g,0 if g else -1,4 if g else 0,rep,policy,'online',budget,True,True,shared))
 if mode=='smoke':
  push(4,4)
  for i in [2,1,4]:push(4,4,i)
 elif mode=='explore':
  push(16,8)
  push(16,16)
  for g in (1,2,4):
   for clients in [8,16]:push(16,clients,g)
 elif mode=='strong':
  push(16,budget)
  rng=random.Random(111+int(socket.gethostname()[-1]))
  for rep in range(3):
   start=len(cases)
   if rep:push(16,budget,rep=rep)
   if budget<16:push(16,16,rep=rep)
   for g in [1,2,4,8]:
    if g<=budget:push(16,16,g,rep)
   section=cases[start:];rng.shuffle(section);cases[start:]=section
 elif mode=='latency':
  for g in [0,1,2,4,8]:
   if g<=budget:push(8,8,g)
 elif mode=='fullcpu':push(16,1)
 else:raise ValueError(mode)
 return cases
if __name__=='__main__':
 for scene in sys.argv[4:]:
  for j in experiments(scene,mode):run(*j)
 print('FINISHED')
