"""All supplied b columns in the follow-up set. Also check all four published x vectors."""
from pathlib import Path as P
import time,tarfile,csv,hashlib,struct,subprocess as sp,json,sys,os,random,socket,math,array
out,base,ref=map(P,sys.argv[1:4])
node=socket.gethostname().split('.')[0]
gpu=os.environ['CUDA_VISIBLE_DEVICES']
for f in (base/'input.sha256',base/'build.sha256',ref/'source.sha256',ref/'binaries.sha256'):
    sp.run(['sha256sum','-c',f],stdout=sp.DEVNULL,check=True)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def get(c):
    d=P('external') if c['cohort']=='followup' else P('.')
    name=c['case']
    p=d/'archives'/(name+'.tar.gz')
    assert sha(p)==c['tar_sha256'],name
    a=d/'mtx'/(name+'.mtx')
    assert sha(a)==c['mtx_sha256']
    with tarfile.open(p) as z:
        target=name+'/'+name+'_b.mtx'
        if target not in z.getnames():return None
        data=z.extractfile(target).read()
        rows,cols=map(int,next(l for l in data.splitlines() if l and not l.startswith(b'%')).split()[:2])
        assert rows==int(c['n']) and cols<=256
        f=out/(name+'.mtx')
        f.write_bytes(data)
        xname=name+'/'+name+'_x.mtx'
        x=z.extractfile(xname).read() if xname in z.getnames() else None
        return a,f,x,rows,cols
env=dict(os.environ,OMP_NUM_THREADS='16',FRONT_THREADS='16',OMP_DYNAMIC='FALSE',CUDSS_DETAILS='1')
for k in 'ACC_METHOD FAMILY CUDSS_GRAPH PAIRED_RHS RHS_INDEX NO_GRAPH PLANS EQUIL ALT PIVOT_TOL NOMATCH OMP_PLACES OMP_PROC_BIND OMP_WAIT_POLICY SEQUENCE EXTERN_PQ'.split():env.pop(k,None)
manifest=out/'records.jsonl'
prev={}
if manifest.exists():
    for line in manifest.read_text().splitlines():
        r=json.loads(line)
        assert r['node']==node and sha(P(r['log']))==r['sha256']
        prev[r['log']]=r
def test(c,i,m,f,seq,cmd,settings,cores):
    name=out/(c+'--'+seq+'--'+m+'--'+str(i)+'.log')
    if str(name) in prev:return prev[str(name)]['rc']
    if m!='pairs' and sp.check_output(['nvidia-smi','-i',gpu,'--query-compute-apps=pid','--format=csv,noheader']).strip():
        raise SystemExit('GPU busy')
    start=time.time()
    with name.open('wb') as dst:
        try:rc=sp.run(['taskset','-c',cores]+cmd,env=settings,stdout=dst,stderr=sp.STDOUT,timeout=300).returncode
        except sp.TimeoutExpired:rc=124
    q=dict(node=node,case=c,phase=seq,method=m,column=i,rc=rc,log=str(name),sha256=sha(name),start=start,wall=time.time()-start,cores=cores,card=gpu)
    with manifest.open('a') as s:s.write(json.dumps(q)+'\n')
    prev[str(name)]=q
    print(len(prev),name.name,rc,round(q['wall'],3),flush=True)
    return rc
def solve(c,phase,a,pa,count):
    for i in range(count):
        opts=['plus','cu10g','v10']
        random.Random(c+node+str(i)).shuffle(opts)
        for m in opts:
            ev=dict(env,PAIRED_RHS=str(pa),RHS_INDEX=str(i))
            if m=='cu10g':
                ev['CUDSS_GRAPH']='1'
                cmd=[base/'family',a,'keep','default']
            else:
                cmd=[base/'plus' if m=='plus' else ref/'solver',a,'10','auto','0','8','7','static']
            test(c,i,m,a,phase,cmd,ev,'48-95')
def dense(buf,n):
    assert buf.startswith(b'%%MatrixMarket matrix array real general')
    v=[s for s in buf.splitlines() if s and not s.startswith(b'%')]
    assert list(map(int,v[0].split()))==[n,1]
    ar=array.array('d',map(float,b' '.join(v[1:]).split()))
    assert len(ar)==n and all(math.isfinite(t) for t in ar)
    return ar
inventory=[]
for d in (P('.'),P('external')):
    for c in csv.DictReader((d/'inventory.csv').open(encoding='utf-8-sig')):
        name=c['case']
        if d==P('.') and name!='circuit_4':continue
        item=get(c)
        if not item:continue
        a,f,x,n,cols=item
        pairs=out/(name+'.bin')
        rc=test(name,0,'pairs',f,'reference',[out/'gen',a,'16','pair',f,pairs],dict(env,OMP_PLACES='cores',OMP_PROC_BIND='close'),'64-79')
        row=dict(case=name,cohort=c['cohort'],n=n,cols=cols,rhs_sha256=sha(f),reference_rc=rc)
        if rc==0:
            assert pairs.stat().st_size==8+n*16*cols
            row['pairs_sha256']=sha(pairs)
        if x is not None:
            b=dense(f.read_bytes(),n);u=dense(x,n)
            published=out/(name+'.given')
            published.write_bytes(struct.pack('ii',n,1)+b.tobytes()+u.tobytes())
            row.update(x_sha256=hashlib.sha256(x).hexdigest(),given_sha256=sha(published))
            if rc==0:
                v=pairs.read_bytes()
                assert v[:8+8*n]==published.read_bytes()[:8+8*n]
                w=array.array('d',v[8+8*n:])
                row['cpu_vs_given']=math.sqrt(math.fsum((l-r)**2 for l,r in zip(u,w))/max(1.e-300,math.fsum(t*t for t in u)))
            solve(name,'given',a,published,1)
        inventory.append(row)
        (out/'pairs.json').write_text(json.dumps(inventory,indent=2))
        if d!=P('.') and rc==0:solve(name,'external',a,pairs,cols)
assert sum(r['cols'] for r in inventory if r['cohort']=='followup')==197 and len(inventory)==14
print('FINISHED',len(prev))
