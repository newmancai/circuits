from batch import run,check,Path,sys,os,sha,sp
import socket,random,json
def cases(mode,cards,budget):
 jobs=[]
 def add(g,n=100,route='dynamic',style='all',c=16,rep=0,op='anchor',threads=32,lanes=6,record=0,**options):
  jobs.append((g,n,route,style,c,rep,op,threads,lanes,record,options))
 if mode=='demo':
  add(1,8,c=8,record=1)
  add(1,8,c=8,threads=128,record=1)
  if cards>=2:add(2,8,c=8,threads=64,record=1)
  add(1,100,threads=64,record=1)
 elif mode=='grid':
  for t in (32,64,128):
   for lanes in (4,16):
    add(1,c=16,threads=t,lanes=lanes,record=1)
 elif mode=='host':
  for i in range(3):
   for s in ['dynamic','static']:
    for v in ['none','anchor']:add(0,route=s,op=v,c=budget,rep=i)
 return jobs
def experiment(d,service,mode):
 cache={};d=Path(d);d.mkdir(exist_ok=True,parents=True)
 budget=len(os.sched_getaffinity(0))
 trials=cases(mode,len(os.environ['CUDA_VISIBLE_DEVICES'].split(',')),budget)
 assert trials
 manifest=d/'jobs.json'
 if manifest.exists():assert json.loads(manifest.read_text())==json.loads(json.dumps(trials))
 else:manifest.write_text(json.dumps(trials))
 done=[]
 for ii,(g,n,route,style,c,rep,op,threads,lanes,trace,options)in enumerate(trials):
  name=f'{ii:03d}--g{g}--c{c}--n{n}--{route}--{style}--{op}--b{threads}--k{lanes}--r{rep}'
  out=d/name
  extra=dict(H2_PQ='1',H2_LANES=str(lanes),H2_T=str(threads),**options)
  if op!='none':extra.update(H2_PREDICT=op)
  if trace:extra.update(H2_TRACE='1',H2_TRACE_PATH=str(out/'trace.bin'))
  if not(out/'result.json').exists():
   result=run(out,'gpu' if g else 'stats',c,g,n,route,style,service=service+'/service',binpath='nupub/coupled',extra=extra)
   if g:
    summary=(out/'broker.log').read_text().splitlines()
    print(summary[0],summary[1],summary[-1],flush=True)
  if ii==0:check(out,cache)
  done.append(out)
 for out in done[1:]:check(out,cache)
 print('FINISHED')
if __name__=='__main__':experiment(*sys.argv[1:])
