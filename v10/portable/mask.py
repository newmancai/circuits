"""Restrict benchmark subprocesses to physical CPUs in the calling job."""
import os
from pathlib import Path
def parse(s):
 cpus=[]
 for block in s.split(','):
  a,_,b=block.partition('-')
  cpus+=range(int(a),int(b or a)+1)
 return cpus
def phy(i):
 p=Path(f'/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list')
 return p.read_text().strip() if p.is_file() else str(i)
a=sorted(os.sched_getaffinity(0));seen=set();chosen=[]
if os.getenv('CPUS'):chosen=parse(os.environ['CPUS'])
else:
 for i in range(len(a)-15):
  block=a[i:i+16]
  if block[-1]-block[0]==15 and len(set(map(phy,block)))==16:
   chosen=block;break
if len(chosen)!=16 or len(set(map(phy,chosen)))!=16 or not set(chosen)<=set(a) or max(chosen)-min(chosen)!=15:
 raise SystemExit('Set CPUS to 16 consecutive allowed physical cores, without SMT pairs.')
print(','.join(str(i) for i in sorted(chosen)))
