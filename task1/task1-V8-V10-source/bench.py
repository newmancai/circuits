"""Finite, restartable H200 benchmark with pinned inputs. No selection by time."""
from pathlib import Path
import os,sys,csv,json,hashlib,time,subprocess as sp,socket,random,shutil
P=Path
out=P(sys.argv[1])
host=socket.gethostname().split('.')[0]
node=int(os.getenv('NODE_INDEX','1' if host=='g0011' else '0'))
assert out.is_dir() and node in (0,1)
gpu=os.environ['CUDA_VISIBLE_DEVICES']
assert gpu.isdigit(),'select one physical GPU'
keys=['NO_GRAPH','PAGEABLE','OLD_PANEL','OLD_UPDATE','OLD_SINGLE_BACK','OLD_BACK','INDIRECT','CPU_MAP','OLD_NORM','NO_RECT','FORCE_RECT','ATOMIC_ONLY','NO_CHECK','IR_LIMIT','FORCE_IR','CWISE','OWNER','GROUP','PANEL_WARPS','RES_CHUNK','SEGMENT_AT','MAP_LIMIT','QUOTA','SYMBOLIC_BUDGET','PIVOT_TOL','AMD_DENSE','AGGRESSIVE','MATCHING','LIMIT','KIND','ND_SEED','MIN_DROP','MATCH_ORD','ALT','PORTFOLIO','ACC_METHOD','CUDSS_GRAPH','EXTERN_PQ','PAIRED_RHS','RHS_INDEX','ROUNDED_REFERENCE','SEQUENCE','PROFILE_ONE','DUMP_PLAN','DUMP_PERM','FAST','OCC','AUDIT','CUDA_MODULE_LOADING','CUDSS_JIT_CACHE_DIR']
env={k:v for k,v in os.environ.items() if k not in keys}
env.update(OMP_NUM_THREADS='16',FRONT_THREADS='16',OPENBLAS_NUM_THREADS='1',CUDSS_DETAILS='1',OMP_DYNAMIC='FALSE',MKL_DYNAMIC='FALSE')
def sha(x):
    h=hashlib.sha256()
    with x.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def capture(*args):return sp.check_output(args,env=env,text=True).strip()
def idle():
    return capture('nvidia-smi','-i',gpu,'--query-compute-apps=pid','--format=csv,noheader')==''
def startup():
    if not idle():raise SystemExit('GPU not idle')
    name=capture('nvidia-smi','-i',gpu,'--query-gpu=name,driver_version,memory.total,pci.bus_id,power.limit','--format=csv')
    assert 'H200' in name
    (out/'platform.txt').write_text('\n'.join([host,time.strftime('%Y-%m-%d %H:%M:%S UTC',time.gmtime()),name,capture('lscpu'),
        capture('nvidia-smi','topo','-m'),capture('nvcc','--version'),capture('g++','--version'),capture('nsys','--version')]))
def matrices():
    data={}
    with open('inventory.csv',encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            name=row['case']
            fpath=P(os.environ['MTX_DIR'],name+'.mtx')
            if not fpath.is_file():fpath=P('mtx',name+'.mtx')
            assert fpath.exists() and sha(fpath)==row['mtx_sha256'],fpath
            data[name]=(row['cohort'],fpath)
    assert len(data)==40
    return data
def execute(folder,c,m,rep,seq='static',extra=None):
    fpath=files[c][1]
    flags={}
    gpuRun=True
    placement=os.getenv('GPU_CORES','48-95')
    if m.startswith('v'):
        cmd=[out/('v10_open' if m=='vopen' else 'solver'),fpath,'10' if m=='vopen' else m[1:],'auto','0','8','7',seq]
    elif m.startswith('cu'):
        version=m[2:4]
        cmd=[out/('ref'+version),fpath,'keep','default']
        if version=='08':flags['ACC_METHOD']='match'
        if 'ir' in m:flags['ACC_METHOD']=('match' if version=='08' else '')+'ir'
        if 'g' in m:flags['CUDSS_GRAPH']='1'
        if seq!='static':flags['SEQUENCE']=seq
    elif m=='pairs':
        gpuRun=False
        cmd=[out/'cpu',fpath,'16','pair',P('rhs',c+'.mtx'),out/'pairs'/(c+'.bin')]
        placement=os.getenv('CPU16','0-15')
    else:
        assert m.startswith('ck')
        gpuRun=False
        th=int(m[2:])
        flags.update(OMP_NUM_THREADS=str(th),MKL_NUM_THREADS=str(th),OMP_PROC_BIND='close',OMP_PLACES='cores')
        placement=os.getenv('CPU'+str(th),'0-'+str(th-1))
        cmd=[out/'cpu',fpath,str(th),'split']
    if extra:flags.update(extra)
    log=out/folder/(c+'--'+m+'--'+str(rep)+'--'+seq+'.log')
    ident=log.as_posix()
    if ident in done:return
    if gpuRun and not idle():raise SystemExit('GPU not idle. Resume this run when idle.')
    start=time.time()
    argv=['taskset','-c',placement]+[str(x) for x in cmd]
    rc=0
    with log.open('wb') as f:
        try:
            rc=sp.run(argv,env=dict(env,**flags),stdout=f,stderr=sp.STDOUT,timeout=int(os.getenv('CASE_TIMEOUT','180'))).returncode
        except sp.TimeoutExpired:
            f.write(b'\nFAIL: case timeout\n')
            rc=124
    seconds=time.time()-start
    lines=log.read_text(errors='replace').strip().splitlines()
    last=lines[-1] if lines else 'EMPTY'
    if not last.startswith(('PASS','PAIRS')) and rc==0:rc=90
    record=dict(host=host,phase=folder,case=c,method=m,rep=rep,seq=seq,log=ident,rc=rc,wall_s=seconds,
                start_unix=start,affinity=placement,options=flags,sha256=sha(log))
    with manifest.open('a') as w:print(json.dumps(record,sort_keys=True),file=w)
    done.add(ident)
    print(len(done),ident,rc,'%.1fs'%seconds,last[:155],flush=True)
def run_static():
    # Per process: two warm-ups, seven measured repetitions. Three fresh
    # launches per original matrix and one per additional matrix per host.
    original=[c for c in files if files[c][0]=='original']
    original.remove('twotone');original.insert(0,'twotone')
    for rep in range(3):
        cases=original if rep!=1 else list(reversed(original))
        for j,c in enumerate(cases):
            methods='v7 v8 v9 v10 vopen cu08 cu10 cu08g cu10g ck48 ck8'.split()
            if rep==0:methods.append('ck1')
            off=(rep*4+j)%len(methods)
            methods=methods[off:]+methods[:off]
            if node:methods.reverse()
            for m in methods:execute('static',c,m,rep)
    for group in ('heldout','development'):
        cases=[c for c in files if files[c][0]==group]
        if node:cases.reverse()
        for j,c in enumerate(cases):
            methods='v10 vopen v7 cu10g cu10 cu08 ck48 ck8'.split()
            if node^(j%2):methods.reverse()
            for m in methods:execute('static',c,m,0)
def run_stress():
    cases=list(files)
    if node:cases.reverse()
    for c in cases:
        for seq in ['perturb','scaled']:
            methods=['v10','cu10g']
            if node:methods.reverse()
            for m in methods:execute('stress',c,m,0,seq)
def run_paired():
    pairs=out/'pairs'
    pairs.mkdir(exist_ok=True)
    original=P('rhs/index.tsv')
    shutil.copyfile(original,out/'rhs.tsv')
    items=[x.split('\t') for x in original.read_text().splitlines()]
    assert len(items)==18 and sum(int(r[2]) for r in items)==36
    if node:items.reverse()
    for _,c,n,digest in items:
        assert sha(P('rhs',c+'.mtx'))==digest
        execute('physical',c,'pairs',0)
        log=out/'physical'/(c+'--pairs--0--static.log')
        if 'PAIRS count='+n not in log.read_text():continue
        pair=pairs/(c+'.bin')
        with (out/'pairs.sha256').open('a') as f:print(sha(pair),c,file=f)
        for k in range(int(n)):
            methods=['v10','cu10g']
            if node:methods.reverse()
            for m in methods:
                execute('physical',c,m,k,'static',dict(PAIRED_RHS=str(pair),RHS_INDEX=str(k)))
def run_ir():
    # Conditional secondary baseline only. Neither successful nor failed
    # default attempts are overwritten.
    bad=set()
    for l in manifest.read_text().splitlines():
        r=json.loads(l)
        if r['rc'] and r['method'] in ('cu10','cu10g','cu08'):
            bad.add((r['phase'],r['case'],r['seq'],r['rep'],r['method'][2:4]))
    for phase,c,seq,rep,v in sorted(bad):
        if phase=='static' and rep>0:continue
        f='ir_'+phase
        (out/f).mkdir(exist_ok=True)
        extra=dict(PAIRED_RHS=str(out/'pairs'/(c+'.bin')),RHS_INDEX=str(rep)) if phase=='physical' else None
        execute(f,c,'cu'+v+'gir',rep,seq,extra)
manifest=out/'manifest.jsonl'
done={json.loads(l)['log'] for l in manifest.read_text().splitlines()} if manifest.exists() else set()
if not done:startup()
files=matrices()
print('checked',host,len(files),'matrices',flush=True)
for phase in sys.argv[2:] or ['static','stress','physical','ir']:
    (out/phase).mkdir(exist_ok=True)
    dict(static=run_static,stress=run_stress,physical=run_paired,ir=run_ir)[phase]()
    print('FINISHED',phase,time.asctime(time.gmtime()),flush=True)
print('FINISHED all',len(done),flush=True)
