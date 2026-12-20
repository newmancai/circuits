"""Verification of a standalone CPU + GPU routing policy, distinct from the GPU headline."""
import hashlib,json,os,csv,sys,subprocess as sp,time,socket
from pathlib import Path as P
sys.path.insert(0,str(P('.').resolve()))
import dispatch
base,reference,out=map(P,sys.argv[1:4])
out.mkdir(exist_ok=True)
machine=socket.gethostname().split('.')[0]
gpu=os.environ['CUDA_VISIBLE_DEVICES']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(cmd):return sp.check_output(cmd,universal_newlines=True).strip()
assert 'H200' in check(['nvidia-smi','-i',gpu,'--query-gpu=name','--format=csv,noheader'])
for file in [base/'inputs',base/'builds',reference/'source.sha256',reference/'binaries.sha256']:
    check(['sha256sum','-c',file])
manifest=out/'index.jsonl'
seen=set()
if manifest.is_file():
    for line in manifest.read_text().splitlines():
        d=json.loads(line)
        assert d['node']==machine and d['hash']==sha(P(d['log']))
        seen.add(d['log'])
for home in (P('.'),P('external')):
  for d in csv.DictReader((home/'inventory.csv').open(encoding='utf-8-sig')):
    name=d['case']
    f=home/'mtx'/(name+'.mtx')
    if not f.is_file():f=P(os.environ['MTX_DIR'])/(name+'.mtx')
    assert sha(f)==d['mtx_sha256']
    backend=dispatch.route(f)
    original=d['cohort']=='original'
    if backend=='gpu' and not original:continue
    for seq in ('static','perturb','scaled'):
      for i in range(3 if original and seq=='static' else 1):
        path=out/(name+'--'+seq+'--'+str(i)+'.log')
        if str(path) in seen:continue
        args=dispatch.command(f,seq,base/'host',reference/'v10_open')
        env=os.environ.copy()
        for k in 'PIVOT_TOL PAIR_PANEL PAIRED_RHS RHS_INDEX FAMILY NOMATCH EXTERN_PQ NO_GRAPH PLANS MATCHING IR_LIMIT ALT CACHE_DIAG OWNER GROUP PAGEABLE TAIL FRONT_COST BACK_COST DEPENDENCIES GATHER_X'.split():env.pop(k,None)
        env.update(OMP_NUM_THREADS='16',OMP_DYNAMIC='FALSE',OMP_PLACES='cores',OMP_WAIT_POLICY='active',FRONT_THREADS='16')
        if backend=='cpu':env['OMP_PROC_BIND']='close'
        elif check(['nvidia-smi','-i',gpu,'--query-compute-apps=pid','--format=csv,noheader']):raise SystemExit('GPU busy')
        t=time.time()
        with path.open('wb') as sink:
            try:rc=sp.run(['taskset','-c','32-47']+args,env=env,stdout=sink,stderr=sp.STDOUT,timeout=180).returncode
            except sp.TimeoutExpired:rc=124
        r=dict(node=machine,case=name,sequence=seq,rep=i,backend=backend,rc=rc,hash=sha(path),log=str(path),
               wall=time.time()-t,start=t,card=gpu,cores='32-47')
        with manifest.open('a') as a:a.write(json.dumps(r)+'\n')
        seen.add(str(path))
        print(len(seen),name,seq,i,backend,rc,round(r['wall'],3),flush=True)
print('FINISHED',len(seen))
