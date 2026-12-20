"""Accuracy-first branch. Timed calls never read a baseline or a fine result.
The independent reference programs are only used by the separate check stage.
For a fresh holdout, run controls, then measure, then check on the same node.
"""
from measure import *
from hybrid import Service
from concurrent.futures import ProcessPoolExecutor
from finecheck import accuracy
import holdout
CPU='p0_noclone-1'
CARD='_gpu-1_workers-100_poll-120_begin-8_rounds-94_nice-0_gate-0_direct-1_pass-2_tr-4_span-16_tpoll-30_trnice-0_pool-100_stick-100_patch-3'
def variants():
    q={}
    for tight in (1,2):
        for k,a in [('base',''),('seed','_cross-2'),('wood','_cross-4'),('x','_cross-1')]:
            tag=k+str(tight)
            q[tag]=CPU+a+'_tight-'+str(tight)
            if k in ('seed','wood','x'):q['gpu'+tag]=q[tag]+CARD
            if k in ('x','seed','wood'):
                for j in (1,2,3,4):
                    acc=k+'c'+str(j)+'t'+str(tight)
                    q[acc]=q[tag]+'_checkdc-'+str(j)
                    q['gpu'+acc]=q[acc]+CARD
            if k in ('x','seed','base'):
                for g in (1,2,3):
                    code=k+'g'+str(g)+'t'+str(tight)
                    alt=g+3 if k=='base'else g
                    q[code]=q[tag]+'_guard-'+str(alt)+('_checkdc-1'if k=='seed'else'')
                    q['gpu'+code]=q[code]+CARD
            if k in ('x','seed'):
                for j in range(1,8):
                    code=k+'m'+str(j)+'t'+str(tight)
                    q[code]=q[k+'g2t'+str(tight)]+'_mesh-'+str(j)
                    q['gpu'+code]=q[code]+CARD
                for j in range(1,10):
                    code=k+'u'+str(j)+'t'+str(tight)
                    q[code]=q[k+'m5t'+str(tight)]+'_guide-'+str(j)
                    q['gpu'+code]=q[code]+CARD
    return q
def keypair(root,where,allow_device=False):
    counters=[]
    events=load(where/'events.csv')
    assert len(events)==100
    for i,r in enumerate(events,1):
        assert int(r['idx'])==i
        base=f'test_{i:03d}'
        b=(where/(base+'_tran.out')).read_bytes()
        w,_,n=waves.export((where/(base+'.raw')).read_bytes())
        assert w==b and int(r['points'])==n and float(r['eta'])<=1.e-10
        text=(where/(base+'.log')).read_text(errors='replace')
        def grab(k):
            found=re.search('^'+k+r' = (\d+)',text,re.M)
            if found:return int(found[1])
            raise RuntimeError((k,where,i))
        tran=grab('Transient iterations')
        q=dict(idx=i,sha=sha(b),points=n,eta=r['eta'],retry=int(r['retry']),
               dc=grab('Total iterations')-tran,tran=tran)
        for source,keys in [('HYBRID','sent accept proof gpu exec rollback bytes timeout error'),
                            ('NXEXT','seeded corrected refused rank tr_gpu tr_sent tested reevaluated same_row rotated meta_bytes less_in less_out reuse_y waitbridge donor abandoned ceiling attempts pauses repeated signals slow_wake relay_jobs relay_flips mesh_points promoted restrained stopped_mesh')]:
            meta='\n'.join(l for l in text.splitlines()if l.startswith(source+' '))
            for k in keys.split():
                q[k]=count(meta,k)
        for k in 'recorded consulted hints limited relaxed waitguide exhausted'.split():
            q[k]=count(meta,k)
        q['rejected_steps']=count('\n'.join(l for l in text.splitlines()if l.startswith('H2STATS ')),'rejected')
        assert q['tr_gpu']<=q['gpu']<=q['exec']
        assert q['sent']==q['accept']+q['rollback'] and not q['timeout']
        rejected=re.findall(r'^NXREJECT status=(\d+) transient=(\d+) it=\d+ requested=\d+ executed=\d+ completed=(\d+) case=(\d+)$',text,re.M)
        assert q['error']==len(rejected)<=q['rollback']
        for code,tr,n,who in rejected:
            # Only logged, uncommitted arithmetic rejections are eligible.
            # Require CPU replay with an identical heat-up and time grid.
            assert 0<int(code)<16 and int(code)&7 and not int(n)and int(who)==i
            assert ('gpu' in where.name or allow_device) and q['sent']>0
        q['reject_codes']=' '.join(x[0]for x in rejected)
        counters.append(q)
    save(where/'summary.csv',counters)
    return counters
def measure(tag,exe,path,src,arms='base1,seed1,wood1,base2,seed2,wood2,gpuseed1,gpuseed2'):
    dst=P(path);dst.mkdir()
    root=P(src);orig=json.loads((root/'config.json').read_bytes())
    names=arms.split(',');methods={n:variants()[n]for n in names}
    section=orig['section'];plan=[r for r in load(P('nextsp/tables/holdout_plan.csv'))if r['section']==section]
    host=socket.gethostname();schedule=random.Random(820864+sum(map(ord,host+section)))
    cfg=dict(host=host,methods=methods,section=section,tag=tag,exe=exe,src=src,cores=sorted(os.sched_getaffinity(0)),
             client=sha((P(tag)/'client').read_bytes()),simulate=sha((P(tag)/'simulate').read_bytes()),
             binary=sha(P(exe).read_bytes())if exe!='-'else None)
    assert len(cfg['cores'])==16 and orig['host']==host and len(names)==len(methods)
    (dst/'config.json').write_text(json.dumps(cfg,indent=2))
    q=[];fail=[]
    server=Service(exe,1,dst/'service.log')if any(n.startswith('gpu')for n in names)else None
    try:
        for t in plan:
            table=t['table'];source=root/table/'table'
            assert sha((source/'public100.sp').read_bytes())==t['input_sha']
            folder=dst/table;folder.mkdir()
            signatures={}
            for j,method in enumerate(schedule.sample(names,len(names))):
                arm=methods[method]
                tmp=path+'_t';where=folder/method
                try:
                    outer,x=launch(tag,arm,tmp,source,extra_env=server.env()if method.startswith('gpu')else None)
                except RuntimeError:
                    if P(tmp).exists():P(tmp).rename(where)
                    fail.append(dict(table=table,method=method))
                    save(dst/'failures.csv',fail);continue
                P(tmp).rename(where)
                counters=keypair(source,where)
                stats={k:sum(r[k]for r in counters)for k in counters[0]if k not in ('idx','sha','eta','reject_codes')}
                assert stats['retry']==int(x['retries'])
                signature=sha(''.join(r['sha']for r in counters).encode())
                k=method.removeprefix('gpu')
                assert signatures.setdefault(k,signature)==signature,(table,method)
                q.append(dict(table=table,input_hash=t['input_sha'],method=method,order=j,full_ms=x['full_ms'],
                         outer_ms=outer,max_eta=x['eta'],signature=signature,**stats))
            if q:save(dst/'runs.csv',q)
            for r in q:
                if r['table']==table and r['error']:
                    same=[a for a in q if a['table']==table and a['method']==r['method'].removeprefix('gpu')]
                    assert len(same)==1 and r['signature']==same[0]['signature'] and not same[0]['error']
            print('SOLVES',table,len(q),'errors',len(fail),flush=True)
    finally:
        if server:server.close()
    print('RUN_COMPLETE',len(q),len(fail))
def score(item):
    folder,ref,names,i=item
    refs={}
    for key in ['gear5','trap5','lte1','lte2']:
        p=ref/f'x{i:03d}'/key/'run.raw'
        txt=p.parent/'wave.out'
        if not txt.is_file():continue
        buf=p.read_bytes()
        w,h=waves.wave(buf)
        assert waves.export(buf)[0]==txt.read_bytes()
        refs[key]=(w,sha(txt.read_bytes()))
    assert 'gear5'in refs or 'trap5'in refs
    rows=[];scores={}
    for m in names:
        b=(folder/m/f'test_{i:03d}_tran.out').read_bytes()
        w=waves.text(b);h=sha(b)
        for key,(r,ref_hash)in refs.items():
            if key.startswith('lte')and key[-1]!=m[-1]:continue
            if (key,h)not in scores:scores[key,h]=accuracy(r,w)
            rows.append(dict(table=ref.name,method=m,idx=i,reference=key,reference_sha=ref_hash,sha=h,
                             identical=int(ref_hash==h),**scores[key,h]))
    return rows
def check(path):
    top=P(path);cfg=json.loads((top/'config.json').read_bytes());root=P(cfg['src'])
    q=load(top/'runs.csv');todo=[];seen=set()
    for row in q:
        t=row['table']
        if t in seen:continue
        seen.add(t)
        calls=[v['method']for v in q if v['table']==t]
        todo.extend((top/t,root/t,calls,i)for i in range(1,101))
    scores=[]
    with ProcessPoolExecutor(max_workers=min(16,len(os.sched_getaffinity(0))))as pool:
        for r in pool.map(score,todo,chunksize=5):scores.extend(r)
    save(top/'scores.csv',scores)
    for m in cfg['methods']:
        pairs=[s for s in scores if s['method']==m]
        fine=[s for s in pairs if s['reference'].endswith('5')]
        peer=[s for s in pairs if s['reference'].startswith('lte')]
        if not fine:continue
        print(m,'fine',sum(s['pass_three']for s in fine),len(fine),
            'time_max',round(max(s['integral_mV']for s in fine),4),
            'peer',sum(s['pass_two']for s in peer),len(peer),'exact',sum(s['identical']for s in peer),flush=True)
    print('SCORED',len(scores))
if __name__=='__main__':
    if sys.argv[1]=='run':measure(*sys.argv[2:])
    elif sys.argv[1]=='check':check(*sys.argv[2:])
    else:raise SystemExit('run TAG RESIDENT OUTPUT CONTROLS [methods], or check OUTPUT')
