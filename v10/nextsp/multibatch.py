"""Scale test with multiple independent Public100 requests. No previous
numerical state may be used across requests. Includes all simulator exits."""
from series import *
from hybrid import metrics
from measure import launch
import random,statistics as st
def topology(start):
    nodes={p.name for i in range(start,start+16)for p in P(f'/sys/devices/system/cpu/cpu{i}').glob('node[0-9]*')}
    assert len(nodes)==1
    return int(nodes.pop()[4:])
def mask(start):return f'{start}-{start+15}'
def percent(a,f):return sorted(a)[max(0,(len(a)*f+99)//100-1)]
def one(tag,where,dst,configs,arm,delays,server,ng,stock,trial,policy,needexact=True):
    ids=[];counters=[];seen=0
    for bank,(cores,root) in enumerate(configs):
        env=options(arm)
        env.update(CPUS=mask(cores),NS_BANK=str(bank),NS_NUMA=str(topology(cores)))
        if ng:env.update(server.env())
        args=['taskset','-c',env['CPUS'],('single_cpu/simulate'if arm=='v2'else tag+'/simulate'),where+str(bank),str(root)]
        ids.append([args,env,delays[bank],open(dst/f'stdout_{bank}.log','wb')])
    busy=[];t0=now()
    for bank,(args,env,delay,fp) in enumerate(ids):
        slack=delay*.001-(now()-t0)*1.e-9
        if slack>0:time.sleep(slack)
        start=now()
        child=sp.Popen(args,env=env,stdout=fp,stderr=sp.STDOUT)
        busy.append((child,start,bank))
    done=[None]*len(busy)
    while busy:
        for job in list(busy):
            child,start,bank=job;rc=child.poll()
            if rc is None:continue
            done[bank]=(rc,start,now())
            busy.remove(job)
        if busy:time.sleep(.00015)
    wall=(max(t for _,_,t in done)-t0)*1.e-6
    spans=[];response=[];allresp=[]
    for bank,(rc,start,end) in enumerate(done):
        ids[bank][3].close()
        if rc:raise RuntimeError((bank,rc,(dst/f'stdout_{bank}.log').read_text(errors='replace')[-700:]))
        d=dst/f'b{bank}';P(where+str(bank)).rename(d)
        t,=load(d/'timing.csv')
        assert float(t['eta'])<=1.e-10 and sha((d/'input.plan').read_bytes())==t['plan']
        span=(end-start)*1.e-6;spans.append(span)
        qq=(end-t0)*1.e-6-delays[bank];response.append(qq)
        rec=collect(d,stock[bank],arm,trial,t,span,{},True)
        v=metrics(d,ng)
        for m in load(d/'counters.csv'):
            seen|=int(float(m.get('mask',0)))
        allresp.extend((int(x['export_ns'])-t0)*1.e-6-delays[bank]for x in load(d/'events.csv'))
        # The event timestamps use CLOCK_MONOTONIC. Guard against a units/epoch mismatch.
        assert min(allresp)>=0 and max(allresp)<=wall
        if needexact:assert rec['exact']==100 and rec['both']==100 and rec['retries']==0
        counters.append(dict(bank=bank,first_core=configs[bank][0],policy=policy,arrival_ms=delays[bank],
              submitted_ms=(start-t0)*1.e-6,exit_ms=(end-t0)*1.e-6,response_ms=qq,**rec,**v))
    save(dst/'tables.csv',counters)
    total=lambda k:sum(r[k]for r in counters)
    return dict(policy=policy,arm=arm,rep=trial,run=dst.name,cards=ng,used=seen.bit_count(),n=len(ids)*100,
                wave_ms=wall,throughput=1e5*len(ids)/wall,slowest_ms=max(spans),max_response=max(response),
                p50_dispatch=percent(allresp,50),p95_dispatch=percent(allresp,95),p99_dispatch=percent(allresp,99),
                eta=max(r['eta']for r in counters),**{k:total(k)for k in
                    'exact both retries gpu exec direct_steps sent hit remote drop cpu_tail rollback move elapsed bytes'.split()})
def bench(tag,exe,path,cards,reps,arrival='sync',methods='v2,static,dynamic,numa',width='4',kind='public'):
    cards=int(cards);reps=int(reps);width=int(width)
    shared=os.environ.get('NX_SHARED_CORES','0')=='1'
    affinity=set(os.sched_getaffinity(0))
    cpus=[min(affinity)]*width if shared else [16,32,48,64][:width]
    assert 1<=width<=4 and 1<=cards<=8
    assert affinity=={i for c in cpus for i in range(c,c+16)}
    d=P(path);d.mkdir()
    cfg=[];ref=[]
    from batch import run as base
    for k,c in enumerate(cpus):
        if kind=='public':
            root=P('publicsrc/task2')
            if not k:
                original=d/'stock'
                current=os.sched_getaffinity(0)
                try:
                    os.sched_setaffinity(0,range(c,c+16))
                    savecpus=os.getenv('CPUS')
                    os.environ['CPUS']=mask(c)
                    launch(tag,'stock',path+'_s',root)
                    P(path+'_s').rename(original)
                finally:
                    os.sched_setaffinity(0,current)
                    if savecpus:os.environ['CPUS']=savecpus
                    else:os.environ.pop('CPUS',None)
        elif kind=='mix':
            from stress import seeds,variation
            mode,seed=seeds('pilot',6,0)[[0,1,3,4][k]]
            root=d/f'table{k}';original=d/f'stock{k}'
            meta=variation.derive(root,mode,seed);(d/f'input{k}.json').write_text(json.dumps(meta))
            current=os.sched_getaffinity(0)
            try:
                os.sched_setaffinity(0,range(c,c+16))
                base(original,backend='klu',clients=16,root=root,binpath='fork47/orig')
            finally:os.sched_setaffinity(0,current)
        else:raise ValueError(kind)
        cfg.append((c,root));ref.append(original)
    delays={'sync':[0]*width,'async':[0,15,50,85][:width]}[arrival]
    labels=methods.split(',')
    arms=dict(v2='v2',control='p0',cpu='p0_workers-100_nice-15',
             static=DEFAULT.replace('gpu-3','gpu-1'),dynamic=DEFAULT,free=DEFAULT+'_stick-0',
             numa=DEFAULT+'_remote-12',local=DEFAULT+'_remote-90',capacity=DEFAULT+'_reserve-256_remote-12')
    if os.getenv('NX_ARM'):
        arms['candidate']=os.environ['NX_ARM']
    arms.update(shared=CPU,pinned=ADAPTIVE.replace('gpu-3','gpu-1'),guided=ADAPTIVE,
                trans=ADAPTIVE+'_tr-4_span-16_tpoll-30_trnice-0_pool-100',
                partial=ADAPTIVE+'_tr-3_span-16_tpoll-100_trnice-0_pool-100')
    resident=arms['trans']+'_stick-100'
    arms.update({f'patch{k}':resident+'_patch-'+str(k)for k in range(4)})
    auto=resident+'_patch-3_fleet-120'
    arms.update(strong=resident,fixedtr=resident.replace('gpu-3','gpu-1'),
                flow=auto,steady=auto+'_off-4',cut=auto+'_off-120',
                fixedpatch=resident.replace('gpu-3','gpu-1')+'_patch-3',
                quick=auto+'_refresh-4',proof=auto+'_verify-1')
    os.environ['NX_SLOTS']=str(width*100)
    config=dict(tag=tag,gpus=os.getenv('CUDA_VISIBLE_DEVICES'),host=socket.gethostname(),width=width,
            kind=kind,arrival=delays,cores=cpus,shared_cores=shared,affinity=sorted(affinity),
            numa=[topology(c)for c in cpus],arms=arms,reps=reps,cards=cards)
    (d/'config.json').write_text(json.dumps(config))
    server=Service(str(P(exe)/'resident'),cards,d/'service.log')
    rounds=[];rng=random.Random(419472+cards+sum(map(ord,socket.gethostname())))
    try:
        for k in range(-1,reps):
            for name in labels if k<0 else rng.sample(labels,len(labels)):
                arm=arms[name];accel='gpu-'in arm
                x=d/f'm{len(rounds):03d}';x.mkdir()
                r=one(tag,path+'_q',x,cfg,arm,delays,server,cards if accel else 0,ref,k,name)
                rounds.append(r);save(d/'runs.csv',rounds)
                print(k,name,'wave',round(r['wave_ms'],2),'gpu',r['gpu'],'cards',r['used'],'move',r['move'],'remote',r['remote'],'p99',round(r['p99_dispatch'],2),'exact',r['exact'],flush=True)
    finally:server.close()
    print('MULTIBATCH_COMPLETE',len(rounds))
if __name__=='__main__':bench(*sys.argv[1:])
