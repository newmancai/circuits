"""Synthetic arrivals. Same input, solver, export and CPU budget in every policy."""
import sys,json,os,csv,copy,runpy,socket,random
from pathlib import Path as P
a=runpy.run_path('arrival/run.py')
u=a['u']
def main(d,timing='stagger',reps='3',variants='stock,stripe,kf,pin,queue,cut,join,adapt',engine='ready1'):
    d=P(d);d.mkdir()
    assert len(os.sched_getaffinity(0))==16 and 1<=int(reps)<=20
    if timing=='train':a['modes']['train']=lambda i:i//10*19000000
    if timing=='groups':a['modes']['groups']=lambda i:i//25*50000000
    offsets=a['runtime'](timing)
    (d/'arrival.json').write_text(json.dumps(dict(mode=timing,release_ns=offsets)))
    src=a['choices'](timing)
    options={k:src[k] for k in ('stock','stripe','kf')}
    for name,mode,win,joins in [('pin',0,0,0),('queue',1,0,0),('cut',1,48,0),('join',1,0,1),('adapt',1,48,1)]:
        cfg=u.variants(engine,16)['kf' if mode else 'stripe']
        cfg['extra'].update(H2_COMPILE='1',H2_STENCIL='15')
        if mode:cfg['extra'].update(H2_STAGE_FIFO='1',H2_WINDOW=str(win),H2_STRIDE='0',H2_ORDER='0',H2_READY_JOIN=str(joins))
        options[name]=cfg
    if engine=='ready2':
        for suffix,method in [('','cut'),('DC','adapt')]:
            for i,key in enumerate(['age','credit','bound','hybrid'],1):
                cfg=copy.deepcopy(options[method])
                cfg['extra']['H2_PACE']=str(i)
                options[key+suffix]=cfg
    rng=random.Random((349483 if engine=='ready2'else 249456)+sum(map(ord,socket.gethostname()+timing)))
    work=[];order=[];names=variants.split(',')
    assert 'stock'in names and len(names)==len(set(names))
    for i in range(int(reps)):
        sample=names.copy();rng.shuffle(sample)
        work.extend((k,dict(n=100,clients=16,**options[k]))for k in sample)
    (d/'jobs.json').write_text(json.dumps(work))
    for i,(k,p)in enumerate(work):
        sub=d/f'{i:03d}--{k}'
        r=u.h.batch(sub,**p)
        assert r['timing']==timing
        for j,x in enumerate(r['runs']):
            t=offsets[j]*1.e-6
            assert x['idx']==j+1 and x['arrival_ms']==t and x['start_ms']>=t and x['queue_ms']>=0
            assert x['end_ms']<=r['full_ms']and abs(x['response_ms']+t-x['end_ms'])<1.e-7
            if k in ('stripe','pin'):assert x['slot']==j%16
            if x.get('share_clone'):
                parent=int(x['share_parent'])-1
                assert r['runs'][parent]['start_ms']>=t and (k in ('join','adapt')or k.endswith('DC'))
        if p.get('extra',{}).get('H2_STAGE_FIFO'):
            line,=[q for q in (sub/'master.log').read_text().splitlines()if q.startswith('SCHEDULE ')]
            log={b:int(v)for b,v in [x.split('=')for x in line.split()[1:]]}
            assert log['peak']<=16 and log['rows']==100 and log['spent_ns']<=16*log['interval_ns']
            assert log['pairs']==sum(x.get('share_clone',0)for x in r['runs'])
            assert log['cuts']==sum(x.get('schedule_cuts',0)for x in r['runs'])
            (sub/'schedule.json').write_text(json.dumps(log))
        order.append((k,sub))
    u.report(d,order)
    for row in csv.DictReader((d/'summary.csv').open()):assert row['exact']==row['script']=='100'
    print('TRAFFIC_OK',timing,flush=True)
if __name__=='__main__':main(*sys.argv[1:])
