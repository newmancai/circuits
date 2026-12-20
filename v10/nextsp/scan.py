"""Whole-table validation with *no substitution*. Missing stock results are
reported as missing. Evaluate every changed or recovered case with two tighter
independent controls. The controls never supply inputs to the timed clients."""
from regrid_bench import *
from stress import seeds,run as generate_reference
import capacitor,rescue_lab
import newrows
from hybrid import metrics
import shutil,concurrent.futures
def analyze_base(root,base):
    if not base.exists():
        try:generate_reference(base,backend='klu',clients=16,root=root,binpath='fork47/orig')
        except RuntimeError:pass
    bad=[];slow=[]
    for i in range(1,101):
        if (base/f'test_{i:03d}_tran.out').is_file():continue
        text=(base/f'test_{i:03d}.log').read_text(errors='replace')
        if (base/f'test_{i:03d}.timeout').is_file():slow.append(i)
        elif 'aborted' not in text:raise RuntimeError((i,text[-500:]))
        bad.append(i)
    return bad,slow
def tighter(tag,base,rows,dest):
    jobs=[];refs={}
    for i in rows:
        d=dest/('control%03d'%i)
        d.mkdir();refs[i]=d
        for policy in ['gear5','trap5']:
            jobs.append((tag,d,base/f'{i:03d}.sp',policy,15))
    if jobs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6)as ex:
            v=list(ex.map(rescue_lab.runone,jobs))
        save(dest/'controls.csv',v)
        for r in v:
            if r['status']:print('control failed',r,flush=True)
    return refs
def cases(seq):
    if seq.startswith('cap/'):
        _,x,y=seq.split('/')
        for count in x.split(','):yield ('cap'+count,int(y))
    else:
        kind,n,lo=seq.split('/')
        if kind=='novel':yield from newrows.seeds(int(n),int(lo))
        else:yield from seeds(kind,int(n),int(lo))
def evaluate(tag,cuda,path,arms,sequence,reps='0',existing=''):
    top=P(path);top.mkdir()
    assert len(os.sched_getaffinity(0))==16
    tests=list(cases(sequence));arms=arms.split(',');reps=int(reps)
    plan={}
    if sequence in ('novel/100/0','novel/100/100','novel/56/200'):
        name={'0':'novel','100':'confirm','200':'last'}[sequence.split('/')[-1]]
        plan={r['name']:r['input_sha']for r in load(P('nextsp/tables')/(name+'_plan.csv'))}
        assert len(plan)==len(tests)
    meta=dict(path=path,host=socket.gethostname(),tag=tag,cuda=cuda,sequence=sequence,inputs=tests,
              cpus=sorted(os.sched_getaffinity(0)),methods=arms,reps=reps,existing=existing)
    (top/'manifest.json').write_text(json.dumps(meta,indent=2))
    results=[];failed=[]
    srv=Service(str(P(cuda)/'resident'),1,top/'service.log')if cuda!='-'else None
    try:
        for profile,seed in tests:
            name=profile+str(seed);dst=top/name;dst.mkdir()
            origin=P(existing)/name if existing else dst
            root=origin/'table';base=origin/'stock'
            if existing:
                assert root.is_dir()and base.is_dir()
                metadata=origin/'input.json'
                if not metadata.is_file():metadata=origin/'derived.json'
                info=json.loads(metadata.read_bytes())
                assert info['input_sha']==sha((root/'public100.sp').read_bytes())
            elif profile.startswith('cap'):
                capacitor.build(root,int(profile[3:]),seed)
                info=json.loads((root/'derived.json').read_bytes())
            elif profile in ('near','wide'):info=newrows.derive(root,profile,seed)
            else:info=variation.derive(root,profile,seed)
            if plan:assert plan[name]==info['input_sha']==sha((root/'public100.sp').read_bytes())
            bad,slow=analyze_base(root,base)
            info.update(unscored=bad,timeouts=slow)
            (dst/'input.json').write_text(json.dumps(info,indent=2))
            refs=tighter(tag,base,bad,dst)
            rng=random.Random(seed+sum(map(ord,meta['host'])))
            for rep in range(-1,reps):
                for a,arm in enumerate(arms if rep<0 else rng.sample(arms,len(arms))):
                    tmp=path+'_t';where=dst/f'b{rep+1:02d}_{a}'
                    use=int(options(arm).get('NS_GPU','0'))
                    try:
                        elapsed,t=launch(tag,arm,tmp,root,extra_env=srv.env()if use else None)
                    except RuntimeError:
                        failed.append(dict(name=name,arm=arm,trial=rep,dir=where.name))
                        save(top/'failed.csv',failed)
                        if P(tmp).is_dir():P(tmp).rename(dst/('failed_'+where.name))
                        continue
                    P(tmp).rename(where)
                    data=errpairs(where,base,refs)
                    new=[e['idx']for e in data if (e['exact']==0 or e['restarted'])and e['idx'] not in refs]
                    if new:
                        refs.update(tighter(tag,base,new,dst));data=errpairs(where,base,refs)
                    def total(k):return sum(int(r[k]or 0)for r in data)
                    def report(e):
                        if e['idx'] not in refs:return 0
                        for alg in ['trap5','gear5']:
                            if e[alg+'_mae']=='':return 0
                            if max(e[alg+'_mae'],e[alg+'_uniform_mae'])>=.001 or min(e[alg+'_corr'],e[alg+'_uniform_corr'])<=.9:return 0
                        return 1
                    for e in data:e.update(controls=int(e['idx']in refs),verified=report(e))
                    save(where/'detail.csv',data)
                    # Extract CPU/GPU accounting even when some stock solutions
                    # are unavailable, without treating a candidate as truth.
                    c=[]
                    for i,e in enumerate(data,1):
                        if e['clone']:continue
                        s=(where/f'test_{i:03d}.log').read_text(errors='replace')
                        c.append({k:float(v)for k,v in re.findall(r'(\w+)=([0-9.eE+-]+)',' '.join(re.findall(r'^(?:HYBRID|NRUN|NXEXT) .+$',s,re.M)))})
                    keys=['gpu','sent','exec','rollback','error','bytes','cpu_tail','withheld','timeout']
                    extra={k:sum(int(y.get(k,0))for y in c)for k in keys}
                    assert extra['timeout']==0
                    record=dict(name=name,arm=arm,trial=rep,dir=where.name,full_ms=float(t['full_ms']),outer_ms=elapsed,
                      n=total('n'),exact=total('exact'),both=total('passboth'),eta=float(t['eta']),attempts=total('failed_attempts'),
                      retry=total('retried'),switched=total('switched'),restarted=total('restarted'),lost=total('lost'),
                      work=total('reported')+total('lost'),nongrid=total('bad'),clones=total('clone'),
                      controls=total('controls'),verified=total('verified'),stock_bad=len(bad),stock_timeout=len(slow),
                      signature=sha(''.join(e['sha']for e in data).encode()),**extra)
                    assert record['n']==100-len(bad)
                    results.append(record)
                    save(top/'runs.csv',results)
                    print(name,rep,a,round(record['full_ms'],2),record['n'],record['exact'],record['both'],record['controls'],record['verified'],record['gpu'],flush=True)
    finally:
        if srv:srv.close()
    print('SCAN_DONE',len(results),len(failed))
if __name__=='__main__':evaluate(*sys.argv[1:])
