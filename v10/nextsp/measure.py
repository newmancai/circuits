"""Paired whole-batch runner. Reference data are only read by the harness after return."""
from pathlib import Path as P
import hashlib,os,time,random,re,csv,statistics as st,json,subprocess as sp,sys,socket,math
sys.path.insert(0,str(P('sweep').resolve()))
import waves
sys.path.insert(0,str(P('engine').resolve()))
import variation
def sha(b):return hashlib.sha256(b).hexdigest()
def load(p):
    with p.open()as f:return list(csv.DictReader(f))
def save(p,q):
    with p.open('w',newline='')as f:
        w=csv.DictWriter(f,list(q[0]));w.writeheader();w.writerows(q)
def stamp(p):
    return re.findall(r'^(?:NEXTSP|CASEPACK|NRUN|HYBRID) .+$',p.read_text(errors='replace'),re.M)
def count(log,key,default=0):
    m=re.search(r'\b'+key+r'=([0-9\.eE+-]+)',log)
    return int(float(m[1]))if m else default
def options(policy):
    e={k:v for k,v in os.environ.items()if not k.startswith(('H2_','NS_','SPICE_'))}
    if policy in ('v2','stock'):return e
    name,*parts=policy.split('_')
    assert name.startswith('p')and name[1:].isdigit()
    e['NS_POLICY']=name[1:]
    for s in parts:
        k,v=s.split('-',1);assert k.isalpha() and v.replace('.','').isalnum()
        e['NS_'+k.upper()]=v
    return e
def launch(tag,case,folder,root,check=False,extra_env=None):
    args=['bash','run-accelerated.sh','quick',folder,'stock']if case=='stock'else [('single_cpu'if case=='v2'else tag)+'/simulate',folder,str(root)]+(['check']if check else[])
    if case=='stock':assert str(root)=='publicsrc/task2'
    before=time.monotonic_ns()
    x=sp.run(args,env={**options(case),**(extra_env or {})},stdout=sp.PIPE,stderr=sp.STDOUT)
    outer=(time.monotonic_ns()-before)*1.e-6
    if x.returncode:
        print('ABORT',case,folder,x.returncode,x.stdout.decode(errors='replace')[-400:],flush=True)
        raise RuntimeError('incomplete simulation')
    d=P(folder);(d/'run.log').write_bytes(x.stdout)
    if case=='stock':return outer,json.loads((d/'result.json').read_bytes())
    t,=load(d/'timing.csv')
    assert sha((d/'input.plan').read_bytes())==t['plan']
    assert (int(t['done_ns'])-int(t['begin_ns']))*1.e-6==float(t['full_ms'])
    assert int(t['first_core'])==min(os.sched_getaffinity(0))
    assert float(t['eta'])<=1.e-10
    return outer,t

def collect(d,ref,run,trial,t,outer,cache,extra=False):
    events=load(d/'events.csv')
    assert len(events)==100
    details=[];counters=[]
    for i,event in enumerate(events,1):
        assert int(event['idx'])==i and int(event['export_ns'])>=int(event['stop_ns'])>=int(event['start_ns'])
        k=f'test_{i:03d}'
        q=(d/(k+'_tran.out')).read_bytes()
        w,_,points=waves.export((d/(k+'.raw')).read_bytes())
        assert q==w and int(event['points'])==points
        val=sha(q)
        base=(ref/(k+'_tran.out')).read_bytes()
        if base==q:z=dict(exact=1,stock=1,uniform=1,peak=0.,mae=0.,mae_uniform=0.)
        else:
            key=(sha(base),val)
            if key not in cache:
                err=waves.metrics(base,q)
                cache[key]=dict(exact=0,stock=int(err['mae']<.001 and err['corr']>.9),
                                  uniform=int(err['uniform_mae']<.001 and err['uniform_corr']>.9),
                                  peak=err['peak'],mae=err['mae'],mae_uniform=err['uniform_mae'])
            z=cache[key]
        raw=(d/(k+'.log')).read_text(errors='replace')
        clone=count(raw,'share_clone')
        def number(label):
            hit=re.search(r'^'+label+r' = (\d+)', raw,re.M)
            if not hit:raise ValueError((label,raw[-500:]))
            return int(hit[1])
        it=number('Total iterations');tran=number('Transient iterations')
        dc=it-tran
        assert 0<=dc and count(raw,'checked_points')==points
        cut=int(event['retry'])
        rec=dict(case=i,sha=val,reference=sha(base),points=points,dc=dc,tran=tran,clone=clone,
                 early=count(raw,'early')*(1-clone),budget=count(raw,'budget')*(1-clone),
                 fail=count(raw,'fail')*(1-clone),tangent=count(raw,'tangent')*(1-clone),retry=cut,
                 reported_dc=dc*(1-clone),eta=float(event['eta']),**z)
        if extra:
            meta=dict(idx=i,trial=trial,arm=run,rc=cut,**{k:float(v)for k,v in re.findall(r'(\w+)=([0-9\.\-+eE]+)', ' '.join(re.findall(r'^(?:HYBRID|NRUN|NXEXT) .+$',raw,re.M)))})
            counters.append(meta)
        details.append(rec)
    if extra and counters:
        keys=sorted(set().union(*(set(m)for m in counters)))
        save(d/'counters.csv',[{k:r.get(k,0.)for k in keys}for r in counters])
    save(d/'cases.csv',details)
    def tot(k):return sum(row[k] for row in details)
    assert tot('retry')==int(t['retries'])
    return dict(arm=run,trial=trial,batch=d.name,full_ms=float(t['full_ms']),outer_ms=outer,
          dc=tot('reported_dc'),tran=tot('tran'),clones=tot('clone'),retries=tot('retry'),points=tot('points'),
          early=tot('early'),budget=tot('budget'),fail=tot('fail'),tangent=tot('tangent'),eta=float(t['eta']),
          exact=tot('exact'),stock=tot('stock'),uniform=tot('uniform'),both=sum(r['stock']*r['uniform']for r in details),
          peak=max(r['peak'] for r in details),mae=max(r['mae']for r in details),mae_uniform=max(r['mae_uniform']for r in details),
          signature=sha(''.join(r['sha']for r in details).encode()))
def main(tag,folder,methods,n='1',root='publicsrc/task2'):
    d=P(folder);d.mkdir()
    n=int(n)
    assert 0<=n<=30 and len(os.sched_getaffinity(0))==16
    names=methods.split(',')
    host=socket.gethostname()
    rng=random.Random(682135+sum(map(ord,host)))
    (d/'input.json').write_text(json.dumps(dict(host=host,tag=tag,root=root,methods=names,reps=n,
                hash=sha((P(root)/'public100.sp').read_bytes()),cores=sorted(os.sched_getaffinity(0)))))
    cache={};runs=[]
    def one(name,i):
        tmp=folder+'_t'
        out,t=launch(tag,name,tmp,root)
        dst=d/f'{len(runs):03d}_{name}'
        P(tmp).rename(dst)
        q=collect(dst,d/'stock',name,i,t,out,cache,True)
        runs.append(q)
        save(d/'runs.csv',runs)
        print(f"{name:19} {i:2d} {q['full_ms']:7.2f} dc={q['dc']:5d} tran={q['tran']:5d} early={q['early']:3d} retry={q['retries']} checks={q['exact']:3d} {q['stock']:3d} {q['uniform']:3d} {q['both']:3d}",flush=True)
    if root=='publicsrc/task2':
        out,ctrl=launch(tag,'stock',folder+'_s',root)
        P(folder+'_s').rename(d/'stock')
    else:
        from batch import run
        run(d/'stock',backend='klu',clients=16,root=root,binpath='fork47/orig')
    for m in names:one(m,-1)
    for trial in range(n):
        for m in rng.sample(names,len(names)):one(m,trial)
    print("COMPLETE",len(runs))
if __name__=='__main__':main(*sys.argv[1:])
