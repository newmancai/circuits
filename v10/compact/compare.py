"""Cross-check the small DAG using static Public9 data and separately
manufactured nonstationary streams. Threads and GPU device are explicit."""
import json,os,subprocess as sp,random,sys,socket,hashlib,time,re
from pathlib import Path as P
sys.path.insert(0,str(P('publicbench').resolve()))
from bench import prepare,digest
from tables import perrun,csvout,digestg
def main(dst,bin='thin3',reps='7'):
 d=P(dst);host=socket.gethostname().split('.')[0]
 root=P('publicsrc/task1')
 row=next(q for q in prepare(root,d)if q['case']=='add32')
 mtx=str(root/row['input']);pair=str(d/'add32.pair')
 gpu=os.environ.get('CUDA_VISIBLE_DEVICES','0').split(',')[0]
 rng=random.Random(sum(map(ord,host))+6219)
 jobs=[]
 for t in range(int(reps)):
  block=[('main',bin+'/test',11,'static',1),('baseline','branch5/test',11,'static',1),('off',bin+'/test',11,'static',0)]
  if P('cpu').is_file():
   for n in [1,2,4,6,8,10,12,14,16]:
    for k in ('split','fused'):block.append((k+str(n),'./cpu',7,k,n))
  if t<3:block.extend((kind,bin+'/test',31,kind,1)for kind in ('scaled','perturb'))
  rng.shuffle(block);jobs.extend([(*j,t)for j in block])
 hashes={};summary=[]
 (d/'manifest.json').write_text(json.dumps(dict(input=row,host=host,device=gpu,cpus=sorted(os.sched_getaffinity(0)),jobs=jobs),sort_keys=True))
 for seq,(name,exe,nt,mode,opt,t)in enumerate(jobs):
  iscpu=exe=='./cpu'
  env={k:v for k,v in os.environ.items()if k not in ('THIN','PAIRED_RHS','TAIL_WIDTH','OLD_UPDATE','NO_CHECK','NO_GRAPH')}
  env.update(PEERS='1',OMP_DYNAMIC='FALSE',OMP_NUM_THREADS=str(opt if iscpu else 16),FRONT_THREADS='16',CUDA_VISIBLE_DEVICES=gpu)
  if name not in ('perturb','scaled'):env['PAIRED_RHS']=pair
  if iscpu:cmd=[exe,mtx,str(opt),mode]
  else:
   cmd=[exe,mtx,'10','auto','0','8',str(nt),mode]
   env.update(THIN=str(opt),DUMP_PERM=str(d/'pq'),DUMP_PLAN=str(d/'plan'))
   if sp.check_output(['nvidia-smi','-i',gpu,'--query-compute-apps=pid','--format=csv,noheader']).strip():raise RuntimeError('GPU busy')
  f=d/(f'{seq:03d}--{name}.log')
  with f.open('wb')as out:
   a=time.perf_counter();rc=sp.run(cmd,env=env,stdout=out,stderr=sp.STDOUT,timeout=90).returncode
   elapsed=time.perf_counter()-a
  s=f.read_text(errors='replace')
  rowinfo=perrun(s,'cpu' if iscpu else 'lu',rc,nt,paired='PAIRED_RHS' in env)
  if not rowinfo['valid']:raise RuntimeError((cmd,s[-300:]))
  if not iscpu:
   sig=(digest(d/'pq'),digest(d/'plan'))
   assert hashes.setdefault(mode,sig)==sig
   rowinfo.update(perm=sig[0],plan=sig[1])
   if name not in ('off','baseline'):assert 'stripe depth='in s and 'thin_fallback=0'in s
   else:assert 'stripe depth=' not in s
  summary.append(dict(case='add32',host=host,method=name,round=t,tag=mode,cards=int(not iscpu),file=f.name,sha256=digest(f),app=digest(exe),wall_s=elapsed,**rowinfo))
  if not iscpu:print(name,t,rowinfo['io'],flush=True)
 csvout(d/'process.csv',summary)
 csvout(d/'summary.csv',digestg(summary,['case','method','cards']))
 x=d/'out.x';env=dict(os.environ,PEERS='1',CUDA_VISIBLE_DEVICES=gpu)
 env.pop('PAIRED_RHS',None)
 with (d/'verify.log').open('wb')as f:
  b=str(d/'add32.rhs.mtx')
  sp.run([bin+'/solve',mtx,b,x],env=env,stdout=f,stderr=sp.STDOUT,check=True)
  sp.run(['pubklu/verify',mtx,b,x,pair],env=env,stdout=f,stderr=sp.STDOUT,check=True)
 assert 'VERIFIED' in (d/'verify.log').read_text()
 print('FINISHED')
if __name__=='__main__':main(*sys.argv[1:])
