import hashlib,json,random,os,time,subprocess as sp,sys,socket,pathlib
P=pathlib.Path
def digest(p):return hashlib.sha256(P(p).read_bytes()).hexdigest()
d=P(sys.argv[1]);mode=sys.argv[2];d.mkdir(exist_ok=True)
allcases='ASIC_100k G2_circuit twotone ASIC_680k ASIC_100ks ASIC_680ks TSOPF_FS_b39_c30 TSOPF_FS_b162_c1'.split()
cases=allcases if len(sys.argv)==3 else sys.argv[3:]
runs=[]
def add(c,kind,ng,rep,**kw):runs.append((c,kind,ng,rep,kw))
for c in cases:
 if mode=='abl':
  add(c,'peer',1,0)
  add(c,'peer',2,0)
  add(c,'peer',4,0)
  for ng in [2,4]:
   for lim,percent in [(2048,10),(4096,20),(8192,20)]:add(c,'peer',ng,0,REMOTE_PCT=percent,MIN_TILES=lim)
  if c in allcases[:3]:
   add(c,'peer',2,0,REPLICA=0)
   add(c,'peer',2,0,ATOMIC_ONLY=0,MIN_TILES=512,SPLIT=1)
   add(c,'peer',1,0,ATOMIC_ONLY=0)
   add(c,'peer',2,0,ATOMIC_ONLY=0,MIN_TILES=512,SPLIT=1,REMOTE_PCT=10)
 elif mode in ['core','core8','pool','pool8']:
  for rep in range(3):
   for ng in [1,2,4]+([8] if mode.endswith('8') else []):
    if mode.startswith('pool'):
     add(c,'pool',ng,rep)
     if ng!=1:add(c,'pool',ng,rep,DYNAMIC=1)
    else:
     add(c,'mg',ng,rep)
     add(c,'peer',ng,rep)
     if ng==1:
      add(c,'cu',ng,rep)
      add(c,'cu',ng,rep,CUDSS_GRAPH=1)
 elif mode=='operators':
  for rep in range(3):
   for op in range(5):
    add(c,'operator',1,rep,OPS=op)
   if rep==0:add(c,'operator',1,rep,OPS=0,REPLAY=1)
 elif mode=='branches':
  for rep in range(3):
   for ng in [1,2,4]:
    add(c,'branches',ng,rep)
 else:raise ValueError(mode)
def cmd(c,k,g,rep,params):
 item=[v.split('  ',1) for v in P('opindex/'+c+'.sha256').read_text().splitlines()]
 file=item[0][1]
 env=dict(os.environ,CUDA_VISIBLE_DEVICES=','.join('45670123'[:g]),OMP_DYNAMIC='FALSE',FRONT_THREADS='16',OMP_NUM_THREADS='16',PEERS=str(g),JOBS='96')
 env.update({k:str(v) for k,v in params.items()})
 if k in ['mg','cu']:
  env.update(CUDSS_DETAILS='1',MG_COUNT=str(g if k=='mg' else 0),SEQUENCE='static')
  return ['mg0/mg',file,'keep','default'],env,None
 env.update(DUMP_PERM=str(d/'scratch.pq'),DUMP_PLAN=str(d/'scratch.nodes'))
 path={'peer':'peer0/test','pool':'pool0/test','operator':'kernels0/test','branches':'branch0/test'}[k]
 return [path,file,'10','auto','0','8','7' if k=='pool' else '11','perturb' if k=='pool' else 'static'],env,[t[0] for t in item[-2:]]
def execute():
 rng=random.Random(291+int(socket.gethostname()[-1]));rng.shuffle(runs)
 ids=','.join('45670123'[:max(x[2] for x in runs)])
 manifest={'mode':mode,'runs':runs,'bench':digest(__file__),'node':socket.gethostname(),'gpus':ids,'cores':sorted(os.sched_getaffinity(0))}
 plan=d/'plan.json';data=json.dumps(manifest,sort_keys=True)
 if plan.exists():assert plan.read_text()==data
 else:plan.write_text(data)
 ledger=d/'run.jsonl'
 done={json.loads(line)['id'] for line in ledger.read_text().splitlines()} if ledger.exists() else set()
 for ix,x in enumerate(runs):
  if ix in done:continue
  c,k,g,rep,params=x
  line,env,expect=cmd(*x)
  guard=sp.check_output(['nvidia-smi','-i',ids,'--query-compute-apps=pid','--format=csv,noheader'],text=True).strip()
  if guard:raise RuntimeError('device occupied')
  name=f'{ix:04d}--{c}--{k}{g}.log'
  t=time.monotonic()
  with (d/name).open('wb') as f:
   try:r=sp.run(line,env=env,stdout=f,stderr=sp.STDOUT,timeout=240).returncode
   except sp.TimeoutExpired:r=124
  elapsed=time.monotonic()-t
  last=(d/name).read_text(errors='replace').strip().splitlines()
  ok=r==0 and last and last[-1].startswith('PASS')
  matched=None
  if ok and expect:
   matched=[digest(env[v]) for v in ['DUMP_PERM','DUMP_PLAN']]
   assert expect==matched,(x,matched,expect)
  entry=dict(id=ix,file=name,sha256=digest(d/name),run=x,rc=r,ok=bool(ok),elapsed=elapsed,app=digest(line[0]),pqplan=matched)
  with ledger.open('a') as h:print(json.dumps(entry),file=h,flush=True)
  print(f'{ix+1}/{len(runs)} {name} {r} {elapsed:.3f}',last[-1][-110:] if last else '',flush=True)
 print('FINISHED')
if __name__=='__main__':execute()
