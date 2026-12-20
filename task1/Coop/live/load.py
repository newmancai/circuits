"""Wider closed-loop workload. All netlists are generated before any measured
process is created. No solved matrix, waveform or reference enters the server."""
import re,sys,os,socket,random
import share as h
def deck(scene,k):
 if scene!='c432-switch' or k<16:return original(scene,k)
 assert k<128
 f=original(scene,k%16)
 data=f.read_bytes()
 q=k//16
 def temp(m):return f'.temp {float(m[1])+q*2.875:.5f}'.encode()
 def vdd(m):return m[1]+f'{float(m[2])*(1+q*.00175):.9g}'.encode()
 data,a=re.subn(rb'(?im)^\.temp\s+([0-9.]+)',temp,data)
 data,b=re.subn(rb'(?im)^(Vdd\s+\S+\s+\S+\s+DC\s+)([0-9.]+)',vdd,data)
 assert a==b==1
 path=h.out/f'{scene}-{k:03d}.cir'
 if path.exists():assert path.read_bytes()==data
 else:path.write_bytes(data)
 return path
original=h.make
h.make=deck
def plan(mode):
 budget=len(os.sched_getaffinity(0))
 def job(n,c,g,rep=0,policy='queue'):
  return ('c432-switch',n,c,g,0 if g else -1,4 if g else 0,rep,policy,'online',budget,True,True,True)
 if mode=='wide32':
  assert budget==32
  return [job(32,32,g) for g in (0,1,2,4)]
 if mode=='tiny8':
  assert budget==8
  return [job(16,1,0)]
 if mode=='recheck':
  assert budget in (8,16,32,48)
  n=max(16,budget)
  seq=[job(n,budget,0)]
  rng=random.Random(20261219+int(socket.gethostname()[-1]))
  for rep in range(3):
   add=[]
   if rep:add.append(job(n,budget,0,rep))
   if budget<n:add.append(job(n,n,0,rep))
   for g in (1,2,4,8):add.append(job(n,n,g,rep))
   rng.shuffle(add);seq.extend(add)
  return seq
 if mode=='overlap':
  assert budget in (16,32,48)
  n=budget*2
  return [job(n,budget,0),job(n,n,0)]+[job(n,n,g)for g in (1,2,4,8)]
 raise ValueError(mode)
if __name__=='__main__':
 for task in plan(h.mode):h.run(*task)
 print('FINISHED')
