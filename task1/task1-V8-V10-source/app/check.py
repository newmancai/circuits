"""Test the open distribution in a clean folder. Main runs remain archived separately."""
from pathlib import Path as P
import sys,subprocess as sp,socket,hashlib,json,csv,time,os,math,tarfile,io
sys.path.insert(0,str(P('app').resolve()))
import route
from types import SimpleNamespace
out=P(sys.argv[1]);root=P(sys.argv[2]).resolve()
out.mkdir(exist_ok=True)
node=socket.gethostname().split('.')[0]
gpu=os.environ['CUDA_VISIBLE_DEVICES']
idx=out/'records.jsonl'
prev={}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if idx.is_file():
    for s in idx.read_text().splitlines():
        r=json.loads(s)
        assert r['node']==node and sha(P(r['log']))==r['hash']
        prev[r['log']]=r
for fname in ['build.sha256','src.sha256']:
    sp.run(['sha256sum','-c',fname],stdout=sp.DEVNULL,check=True)
def run(a,case,i,mode='bench'):
    seq=a.sequence
    backend,cmd,env=route.command(a)
    fn=out/(case+'--'+mode+'--'+seq+'--'+str(i)+'.log')
    if str(fn) in prev:return prev[str(fn)]
    env['HOST_THREADS']='16'
    if backend=='gpu':
        busy=sp.check_output(['nvidia-smi','-i',gpu,'--query-compute-apps=pid','--format=csv,noheader']).strip()
        if busy:raise SystemExit("card busy")
    # Use the same user entry point as in the distribution.
    action=['bash','run.sh',a.cmd,str(a.matrix)]
    if mode=='bench':action+=['--sequence',seq]
    else:action+=[str(a.rhs),str(a.output)]
    action+=['--backend',a.backend]
    env0=dict(os.environ)
    for k in 'PAIRED_RHS RHS_INDEX PAGEABLE NO_GRAPH FORCE_IR IR_LIMIT NO_CHECK CKTSO_DIR MTX_DIR OMP_WAIT_POLICY OMP_PROC_BIND OMP_PLACES SYMBOLIC_BUDGET'.split():env0.pop(k,None)
    start=time.time()
    with fn.open('wb') as s:
        try:rc=sp.run(['taskset','-c','16-31']+action,env=env0,timeout=300,stdout=s,stderr=sp.STDOUT).returncode
        except sp.TimeoutExpired:rc=124
    q=dict(node=node,case=case,mode=mode,backend=backend,seq=seq,rep=i,rc=rc,log=str(fn),hash=sha(fn),
           card=gpu,affinity='16-31',start=start,wall=time.time()-start)
    if a.cmd=='solve' and rc==0:q['solution_sha']=sha(P(a.output))
    with idx.open('a') as f:f.write(json.dumps(q)+'\n')
    prev[str(fn)]=q
    print(len(prev),fn.name,backend,rc,round(q['wall'],3),flush=True)
    return q
def vector(raw):
    lines=[l for l in raw.splitlines() if l and not l.startswith(b'%')]
    n,cols=map(int,lines[0].split())
    v=list(map(float,b' '.join(lines[1:]).split()))
    assert cols==1 and len(v)==n and all(map(math.isfinite,v))
    return v
def actual(d,q,f):
    c=q['case']
    archive=d/'archives'/(c+'.tar.gz')
    assert sha(archive)==q['tar_sha256']
    with tarfile.open(archive) as z:
        x=vector(z.extractfile(c+'/'+c+'_x.mtx').read())
        b=out/(c+'_b.mtx')
        b.write_bytes(z.extractfile(c+'/'+c+'_b.mtx').read())
    stats=[]
    for m in (['cpu','gpu'] if len(x)<80000 else ['gpu']):
        a=SimpleNamespace(cmd='solve',matrix=f,sequence=m,rhs=b,output=out/(c+'-'+m+'.sol'),backend=m)
        q=run(a,c,0,'posted')
        assert not q['rc'] and sha(a.output)==q['solution_sha']
        v=vector(a.output.read_bytes())
        assert len(x)==len(v)
        err=math.sqrt(math.fsum((p-j)**2 for p,j in zip(x,v))/math.fsum(t*t for t in x))
        assert err<=1.e-6
        stats.append(dict(case=c,backend=m,relative=err,n=len(x)))
    return stats
stats=[]
for d in (root,root/'external'):
    for q in csv.DictReader((d/'inventory.csv').open(encoding='utf-8-sig')):
        c=q['case'];f=d/'mtx'/(c+'.mtx')
        if not f.is_file():f=P(os.environ['MTX_DIR'])/(c+'.mtx')
        assert sha(f)==q['mtx_sha256']
        first=q['cohort']=='original'
        for seq in ['static','scaled','perturb'] if first else ['static']:
            for i in range(3 if first and seq=='static' else 1):
                a=SimpleNamespace(cmd='bench',matrix=f,sequence=seq,backend='auto')
                run(a,c,i)
        if c in ('circuit_1','circuit_2','circuit_3','circuit_4'):
            stats+=actual(d,q,f)
            (out/'given.json').write_text(json.dumps(stats,indent=2))
print("FINISHED",len(prev),len(stats))
