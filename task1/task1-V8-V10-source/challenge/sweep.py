"""Alternate cuDSS and CKTSO algorithms on exactly the same 40 files.
No failure-conditional pruning. A single KLU IR is always charged.
"""
import time,subprocess as sp,os,sys,hashlib,pathlib,random,socket,csv,json
P=pathlib.Path
d=P(sys.argv[1]);base=P(sys.argv[2])
host=socket.gethostname().split('.')[0]
f=d/'manifest.jsonl'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
seen={r['log']:r for r in (map(json.loads,f.read_text().splitlines()) if f.exists() else [])}
for k,v in seen.items():assert sha(P(k))==v['sha256']
avail=[]
for r in csv.DictReader(open('inventory.csv',encoding='utf-8-sig')):
    c=r['case']
    p=P(os.environ['MTX_DIR'],c+'.mtx')
    if not p.is_file():p=P('mtx',c+'.mtx')
    assert sha(p)==r['mtx_sha256']
    avail.append((c,p,r['cohort']=='original'))
assert len(avail)==40
order=['amd','multi','general','btf','colamd','ck8f','ck48f']
def test(c,p,tag,i):
    out=d/(c+'--'+tag+'--'+str(i)+'.log')
    if str(out) in seen:return
    env=dict(os.environ,OMP_DYNAMIC='FALSE',MKL_DYNAMIC='FALSE',CUDSS_DETAILS='1')
    for k in ['ACC_METHOD','FAMILY','NOMATCH','PAIRED_RHS','EXTERN_PQ','SEQUENCE','CUDSS_GRAPH']:env.pop(k,None)
    if tag.startswith('ck'):
        nt=int(tag[2:-1])
        env.update(OMP_NUM_THREADS=str(nt),MKL_NUM_THREADS=str(nt),OMP_PLACES='cores',OMP_PROC_BIND='close')
        cores='0-'+str(nt-1)
        cmd=[base/'cpu',p,str(nt),'fused']
    elif tag=='kluir':
        cores='4';cmd=[d/'ki',p,'7']
    else:
        cores='48-95'
        busy=sp.check_output(['nvidia-smi','-i',os.environ['CUDA_VISIBLE_DEVICES'],'--query-compute-apps=pid','--format=csv,noheader']).strip()
        if busy:raise SystemExit('card not idle')
        if tag in ['btf','colamd']:env['NOMATCH']='1'
        else:env['CUDSS_GRAPH']='1'
        if tag in ['multi','general']:env['FAMILY']=tag
        cmd=[d/'family',p,'keep',tag if tag in ['amd','btf','colamd'] else 'default']
    start=time.time()
    with out.open('wb') as sink:
        try:rc=sp.run(['taskset','-c',cores]+cmd,env=env,stdout=sink,stderr=sp.STDOUT,timeout=180).returncode
        except sp.TimeoutExpired:rc=124
    record=dict(host=host,case=c,method=tag,log=str(out),rep=i,rc=rc,start=start,elapsed=time.time()-start,sha256=sha(out))
    with f.open('a') as log:log.write(json.dumps(record)+'\n')
    print(c,tag,i,rc,round(record['elapsed'],3),flush=True)
for c,p,original in avail:
    for i in range(3 if original else 1):
        opts=order.copy()
        if original:opts.append('ck1f')
        if c=='twotone':opts.append('kluir')
        random.Random('sweep'+c+host+str(i)).shuffle(opts)
        for opt in opts:test(c,p,opt,i)
print('FINISHED')
