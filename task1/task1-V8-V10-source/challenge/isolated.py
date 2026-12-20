"""One solver process at a time. Record all settings and exit codes in the same cohort order."""
import csv,subprocess as sp,os,sys,socket,hashlib,json,time,random
from pathlib import Path as P
ref=P(sys.argv[1]);out=P(sys.argv[2])
out.mkdir(exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for f in (ref/'input.sha256',ref/'build.sha256'):
    sp.run(['sha256sum','-c',f],stdout=sp.DEVNULL,check=True)
node=socket.gethostname().split('.')[0]
idx=out/'index.jsonl'
past={}
if idx.is_file():
    for line in idx.read_text().splitlines():
        r=json.loads(line)
        assert r['node']==node and r['hash']==sha(P(r['log']))
        past[r['log']]=r
p=out/'platform.txt'
if not p.exists():p.write_text(sp.check_output(['lscpu'],universal_newlines=True)+str(sorted(os.sched_getaffinity(0)))+'\n')
assert set(range(48)).issubset(os.sched_getaffinity(0))
def submit(file,c,rep,threads,mode):
    log=out/(c+'--'+str(threads)+'--'+mode+'--'+str(rep)+'.log')
    if str(log) in past:return
    env=dict(os.environ,OMP_NUM_THREADS=str(threads),MKL_NUM_THREADS=str(threads),OMP_DYNAMIC='FALSE',MKL_DYNAMIC='FALSE',
             OMP_PLACES='cores',OMP_PROC_BIND='close')
    for k in ('PAIRED_RHS','RHS_INDEX','OMP_WAIT_POLICY','CPU_ORD','SEQUENCE'):env.pop(k,None)
    affinity='0-'+str(threads-1)
    st=time.time()
    with log.open('wb') as f:
        try:rc=sp.run(['taskset','-c',affinity,ref/'cpu',file,str(threads),mode],env=env,stdout=f,stderr=sp.STDOUT,timeout=300).returncode
        except sp.TimeoutExpired:rc=124
    r=dict(node=node,case=c,threads=threads,mode=mode,rep=rep,rc=rc,log=str(log),affinity=affinity,
        hash=sha(log),start=st,wall=time.time()-st)
    with idx.open('a') as q:q.write(json.dumps(r)+'\n')
    past[str(log)]=r
    print(len(past),c,rep,threads,mode,rc,round(r['wall'],3),flush=True)
for d in [P('.'),P('external')]:
    for q in csv.DictReader((d/'inventory.csv').open(encoding='utf-8-sig')):
        c=q['case']
        f=d/'mtx'/(c+'.mtx')
        if not f.is_file():f=P(os.environ['MTX_DIR'])/(c+'.mtx')
        assert sha(f)==q['mtx_sha256']
        tiny=int(q['n'])<20000
        for i in range(3 if q['cohort']=='original' else 1):
            opts=[(n,mode) for n in ([1,4] if tiny else [])+[8,16,32,48] for mode in ['split','fused']]
            random.Random(node+c+str(i)).shuffle(opts)
            for n,m in opts:submit(f,c,i,n,m)
print('FINISHED',len(past))
