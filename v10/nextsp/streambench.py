"""Measured streaming experiment. Generate all inputs and run 100 original
KLU processes per distinct table before any timing. Reuse no simulation state.
The comparison below is intentionally stricter than the public verifier."""
from stream import *
from batch import run as stock
def make(d,pattern,tag):
    roots=[];inputs=[];refs={}
    if pattern in ('bursts','gentle'):
        seed=194793826 if pattern=='bursts'else 29794055
        rng=random.Random(seed)
        starts=[0,185,190,195,210,395,570,600,610,660,845,995] if pattern=='bursts'else [0,180,410,600,725,790,800,815]
        for k,at in enumerate(starts):
            path=d/f'input{k:02d}'
            meta=variation.derive(path,'local'if k%2==0 else 'mix',rng.randrange(1000000,9999999))
            inputs.append(dict(at_ms=at,root=str(path),**meta))
            roots.append((at,str(path)))
    else:
        roots=queue(pattern)
        for at,path in roots:
            inputs.append(dict(at_ms=at,root=path,input_sha=sha((P(path)/'public100.sp').read_bytes())))
    (d/'inputs.json').write_text(json.dumps(inputs,indent=1))
    for _,name in roots:
        if name in refs:continue
        dest=d/f'stock{len(refs):02d}'
        tests={}
        if os.getenv('NX_RECOVERY','0')!='0':
            from scan import analyze_base,tighter
            missing,late=analyze_base(P(name),dest)
            tests=tighter(tag,dest,missing,dest)
            (dest/'comparison.json').write_text(json.dumps(dict(missing=missing,timeout=late)))
        else:stock(dest,backend='klu',clients=16,root=P(name),binpath='fork47/orig')
        refs[name]=(dest,tests)
    return roots,refs
def verify(dst,rep,requests,refs,tag):
    result=[];counters=[];devices=0
    for rec in requests:
        b=dst/f"b{rec['idx']:04d}"
        t,=load(b/'timing.csv')
        base,tests=refs[rec['root']]
        if os.getenv('NX_RECOVERY','0')!='0':
            from scan import errpairs,tighter
            data=errpairs(b,base,tests)
            new=[x['idx']for x in data if (x['exact']==0 or x['restarted']) and x['idx'] not in tests]
            if new:tests.update(tighter(tag,base,new,base));data=errpairs(b,base,tests)
            verified=0
            for x in data:
                if x['idx']in tests:
                    passed=all(x[alg+'_mae']!='' and max(x[alg+'_mae'],x[alg+'_uniform_mae'])<.001 and
                       min(x[alg+'_corr'],x[alg+'_uniform_corr'])>.9 for alg in ['gear5','trap5'])
                    verified+=int(passed)
                if x['clone']:continue
                for file in b.glob('test_%03d.*log'%x['idx']):
                    raw=file.read_text(errors='replace')
                    y=dict(re.findall(r'(\w+)=([0-9.eE+-]+)',' '.join(re.findall(r'^(?:HYBRID|NRUN|NXEXT) .+$',raw,re.M))))
                    counters.append(y);devices|=int(float(y.get('mask',0)))
            score=dict(signature=sha(''.join(x['sha']for x in data).encode()),n=sum(x['n']for x in data),
                tests=len(tests),verified=verified,exact=sum(int(x['exact']or 0)for x in data),both=sum(int(x['passboth']or 0)for x in data))
            assert score['tests']==score['verified'],score
        else:
            score=collect(b,base,rec['backend'],rep,t,rec['run_ms'],{},True)
            assert score['exact']==score['both']==100 and score['retries']==0
            score.update(n=100,tests=0,verified=0)
            for x,y in zip(load(b/'cases.csv'),load(b/'counters.csv')):
                if int(x['clone']):continue
                counters.append(y)
                devices|=int(float(y.get('mask',0)))
        result.append(dict(**rec,**{k:score[k]for k in ['exact','both','n','tests','verified']},signature=score['signature']))
    save(dst/'checked.csv',result)
    keys='gpu exec sent accept proof hit rollback drop move bytes tr_sent tr_gpu tr_cpu tr_batch tr_on tr_off timeout error pauses repeated leads lead_ns'.split()
    sums={k:sum(int(float(x.get(k,0)or 0))for x in counters)for k in keys}
    assert sums['timeout']==0 and sums['sent']==sums['accept']+sums['rollback']
    return dict(exact=sum(x['exact']for x in result),both=sum(x['both']for x in result),used=devices.bit_count(),
                controls=sum(x['tests']for x in result),verified=sum(x['verified']for x in result),comparable=sum(x['n']for x in result),
                signature=sha(''.join(x['signature']for x in result).encode()),
                **{('kernel_error' if k=='error' else k):v for k,v in sums.items()})
def bench(tag,exe,path,cards,width,reps,pattern,arms='v2,dc,fixed,all,flow',life='warm'):
    d=P(path);d.mkdir(mode=0o700);cards,width,reps=map(int,(cards,width,reps))
    assert 1<=width<=4 and 1<=cards<=8 and 1<=reps<=24 and life in ('warm','cold')
    assert len(os.sched_getaffinity(0))==16
    inputs,refs=make(d,pattern,tag)
    choices=arms.split(',')
    assert len(choices)==len(set(choices)) and all(x in POLICIES for x in choices)
    rng=random.Random(7895310+sum(map(ord,socket.gethostname())))
    (d/'config.json').write_text(json.dumps(dict(tag=tag,exe=exe,path=path,pattern=pattern,cards=cards,
       boot_floor=int(os.getenv('NX_BOOT_FLOOR','8')),
       width=width,recovery=os.getenv('NX_RECOVERY','0'),devices=os.getenv('CUDA_VISIBLE_DEVICES'),cores=sorted(os.sched_getaffinity(0)),
       reps=reps,life=life,host=socket.gethostname(),methods={k:POLICIES[k]for k in choices},
       client=sha(P(tag,'client').read_bytes()),service=sha(P(exe,'resident').read_bytes())),indent=2))
    rows=[];os.environ['NX_SLOTS']=str(100*width)
    server=Service(str(P(exe)/'resident'),cards,d/'service.log')if life=='warm'else None
    try:
        for rep in range(-1 if server else 0,reps):
            for method in choices if rep<0 else rng.sample(choices,len(choices)):
                out=d/f'u{len(rows):03d}'
                r,requests=submit(tag,exe,out,cards,width,inputs,method,server)
                r.update(rep=rep,path=out.name,**verify(out,rep,requests,refs,tag))
                if rows:assert r['signature']==rows[0]['signature']
                if method=='check':assert r['proof']==r['accept']
                assert not r['error']
                rows.append(r);save(d/'runs.csv',rows)
                print(rep,method,'ms',round(r['wall_ms'],2),'queue',round(r['queue_ms'],2),
                      'p99',round(r['p99_ms'],2),'on',r['tr_on'],'off',r['tr_off'],'exact',r['exact'],flush=True)
    finally:
        if server:server.close()
    print('STREAM_CHECKED',len(rows),len(inputs))
if __name__=='__main__':bench(*sys.argv[1:])
