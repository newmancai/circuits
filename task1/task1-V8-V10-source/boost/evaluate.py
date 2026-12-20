"""Independent follow-up. Record all attempts and preserve the earlier baseline."""
from pathlib import Path as P
import csv,subprocess as sp,time,os,sys,random,hashlib,socket,json
base=P(sys.argv[1]);old=P(sys.argv[2]);out=P(sys.argv[3])
sections=sys.argv[4:] or ['static','physical','stress']
assert set(sections)<={'static','physical','stress','cpu','physical_extra'}
out.mkdir(exist_ok=True)
host=socket.gethostname().split('.')[0]
gpu=os.environ['CUDA_VISIBLE_DEVICES']
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def checked(cmd):return sp.check_output(cmd,universal_newlines=True).strip()
for name in [base/'input.sha256',base/'build.sha256',old/'source.sha256',old/'binaries.sha256']:
    checked(['sha256sum','-c',name])
file=out/'records.jsonl'
done={}
if file.is_file():
    for s in file.read_text().splitlines():
        row=json.loads(s)
        assert row['host']==host and sha(P(row['file']))==row['sha256']
        done[row['file']]=row
def idle():
    return not checked(['nvidia-smi','-i',gpu,'--query-compute-apps=pid','--format=csv,noheader'])
slot=out/'platform.txt'
info=checked(['nvidia-smi','-i',gpu,'--query-gpu=index,name,pci.bus_id,memory.total,driver_version','--format=csv'])
assert 'H200' in info
if slot.exists():assert info in slot.read_text()
else:slot.write_text(host+'\n'+info+'\n'+checked(['lscpu'])+'\n')
items={}
for root in (P('.'),P('external')):
    for d in csv.DictReader((root/'inventory.csv').open(encoding='utf-8-sig')):
        c=d['case']
        mtx=root/'mtx'/(c+'.mtx')
        if not mtx.is_file():mtx=P(os.environ['MTX_DIR'],c+'.mtx')
        assert sha(mtx)==d['mtx_sha256'] and c not in items
        items[c]=d,mtx
assert len(items)==60
def test(c,phase,method,rep=0,pairs=None):
    path=out/(c+'--'+phase+'--'+method+'--'+str(rep)+'.log')
    if str(path) in done:return
    d,f=items[c]
    env=dict(os.environ,OMP_NUM_THREADS='16',FRONT_THREADS='16',OPENBLAS_NUM_THREADS='1',OMP_DYNAMIC='FALSE',MKL_DYNAMIC='FALSE',CUDSS_DETAILS='1')
    for k in 'ACC_METHOD CUDSS_GRAPH EXTERN_PQ NOMATCH FAMILY PAIRED_RHS RHS_INDEX SEQUENCE STORAGE DEFER_PIVOTS CACHE_DIAG EXACT_ZEROS NO_GRAPH PAIR_PANEL CHAIN PLANS EQUIL PIVOT_TOL NO_CHECK NO_RECT QUOTA IR_LIMIT OWNER GROUP SYMBOLIC_BUDGET MATCHING FORCE_IR PORTFOLIO ALT CAREFUL'.split():
        env.pop(k,None)
    if int(d['n'])>=1000000:env['SYMBOLIC_BUDGET']='275000000'
    seq=phase if phase in ('perturb','scaled') else 'static'
    cores=os.getenv('VALIDATION_CORES','16-31')
    if pairs is not None:env.update(PAIRED_RHS=str(pairs),RHS_INDEX=str(rep))
    if method in ('v10','plus'):
        exe=base/'plus' if method=='plus' else (old/'solver' if int(d['n'])<1000000 else base/'wide')
        cmd=[exe,f,'10','auto','0','8','7',seq]
    elif method in ('cu10g','multi','amd','cu10','cu10gir'):
        if method!='cu10':env['CUDSS_GRAPH']='1'
        if method=='multi':env['FAMILY']='multi'
        if method=='cu10gir':env['ACC_METHOD']='ir'
        if seq!='static':env['SEQUENCE']=seq
        cmd=[base/'family',f,'keep','amd' if method=='amd' else 'default']
    else:
        assert method.startswith('ck')
        nt=int(method[2:]);cores='0-'+str(nt-1)
        env.update(OMP_NUM_THREADS=str(nt),OMP_PROC_BIND='close',OMP_PLACES='cores')
        cmd=[base/'cpu',f,str(nt),'split']
    if not method.startswith('ck') and not idle():raise SystemExit('card busy, resume when idle')
    start=time.time()
    with path.open('wb') as g:
        try:rc=sp.run(['taskset','-c',cores]+cmd,env=env,stdout=g,stderr=sp.STDOUT,timeout=360).returncode
        except sp.TimeoutExpired:rc=124
    rec=dict(host=host,case=c,phase=phase,method=method,rep=rep,cohort=d['cohort'],start=start,elapsed=time.time()-start,
      file=str(path),rc=rc,cores=cores,sha256=sha(path),card=gpu)
    with file.open('a') as f:f.write(json.dumps(rec)+'\n')
    done[str(path)]=rec
    print(len(done),path.name,rc,round(rec['elapsed'],3),flush=True)
if 'static' in sections:
    for c,(d,f) in items.items():
        for i in range(3 if d['cohort']=='original' else 1):
            opts=['v10','plus','cu10g']
            if d['cohort']=='followup':opts+=['cu10','multi','amd']
            random.Random(c+host+str(i)).shuffle(opts)
            for k in opts:test(c,'static',k,i)
if 'physical' in sections:
    for _,c,n,_ in (line.split('\t') for line in (old/'rhs.tsv').read_text().splitlines()):
        pairs=old/'pairs'/(c+'.bin')
        for i in range(int(n)):
            for k in ['plus','cu10g','v10']:test(c,'physical',k,i,pairs)
if 'stress' in sections:
    for c,(d,f) in items.items():
        for phase in ['perturb','scaled']:
            for k in (['plus','cu10g','v10'] if d['cohort']=='followup' else ['plus']):test(c,phase,k)
if 'cpu' in sections:
    for c,(d,f) in items.items():
        if d['cohort']=='followup':
            for k in ['ck8','ck48']:test(c,'cpu',k)
print('FINISHED',len(done))
