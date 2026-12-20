"""Portable, closed-loop NGSPICE test with an explicit shared CPU affinity."""
import argparse,os,sys,time,json,math,csv,statistics
from pathlib import Path
a=argparse.ArgumentParser()
a.add_argument('dest',type=Path)
a.add_argument('--scene',choices=['adder','ro17','adder-long','ro17-long','c432','c432-wide','c432-switch'],default='c432-switch')
a.add_argument('--decks',type=int,default=16)
a.add_argument('--budget',type=int,default=8)
a.add_argument('--clients',type=int)
a.add_argument('--gpus',default='1,2,4',help='comma-separated counts, 0 for CPU alone')
a.add_argument('--reps',type=int,default=1)
a.add_argument('--serial',action='store_true')
a.add_argument('--backend',default='online47')
opt=a.parse_args()
if not __debug__:a.error('run without -O')
out=opt.dest.resolve()
if out.exists():a.error('use a new output directory to avoid stale results')
budget,n=opt.budget,opt.decks
if not (0<n<=(128 if opt.scene=='c432-switch' else 16 if opt.scene.startswith('c432') else 32) and 1<=budget<=128 and 1<=opt.reps<=50):a.error('deck count, CPU budget or repetitions out of range')
threads=opt.clients or n
if not 1<=threads<=n:a.error('clients must fit the number of decks')
cores=sorted(os.sched_getaffinity(0))
try:first=next(c for c in cores if c+budget<=1024 and set(range(c,c+budget))<=set(cores))
except StopIteration:a.error('need a contiguous CPU subset within the current affinity')
os.sched_setaffinity(0,range(first,first+budget))
gpus=list(dict.fromkeys(int(g)for g in opt.gpus.split(',')if int(g)))
if gpus and not (0<min(gpus)<=max(gpus)<=min(budget,threads,8)):a.error('card counts must fit the client and CPU budgets')
if 'CUDA_VISIBLE_DEVICES' not in os.environ:os.environ['CUDA_VISIBLE_DEVICES']=','.join(str(i) for i in range(max(gpus,default=0)))
devs=os.environ['CUDA_VISIBLE_DEVICES'].split(',')
if gpus and (len(devs)<max(gpus) or any(not s.strip() for s in devs)):a.error('insufficient CUDA_VISIBLE_DEVICES')
sys.argv=[__file__,opt.backend,str(out),'user']
from load import h
trials=[]
def run(g,t,rep):
 h.run(opt.scene,n,t,g,0 if g else -1,4 if g else 0,rep,'queue','online',budget,True,True,True)
for r in range(opt.reps):
 cpu=list(dict.fromkeys(([1] if opt.serial else [])+[min(n,budget),threads]))
 for t in cpu:run(0,t,r)
 for g in gpus[r%len(gpus):]+gpus[:r%len(gpus)] if gpus else []:run(g,threads,r)
for f in sorted(out.glob('*/result.json')):
 b=json.loads(f.read_text())
 if b['valid']!=n or (b['cards'] and not b['gpu']):raise SystemExit('accuracy or GPU utilization check failed for '+f.parent.name)
 x={k:b[k]for k in ['scene','cases','budget','clients','cards','rep','total_ms','ready_ms','gpu','fallback','skipped','valid']}
 x.update(worst_mae=max(j['mae']for j in b['runs']),min_corr=min(j['corr']for j in b['runs']))
 trials.append(x)
assert len(trials)==opt.reps*(len(cpu)+len(gpus))
with (out/'summary.csv').open('x',newline='') as s:
 w=csv.DictWriter(s,list(trials[0]));w.writeheader();w.writerows(trials)
def wall(g,t):return statistics.median(x['total_ms']for x in trials if x['cards']==g and x['clients']==t)
best=min(wall(0,t) for t in cpu)
for g in gpus:
 x=wall(g,threads)
 print(f'cards={g} total={x*0.001:.5f} s speedup_vs_best_tested_CPU={best/x:.4f}'+(f' speedup_vs_serial={wall(0,1)/x:.4f}' if 1 in cpu else ''))
print('FINISHED',out/'summary.csv')
