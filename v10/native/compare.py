"""Same 16 CPUs, independent process clocks. Read logs after the command exits."""
from pathlib import Path as P
import csv,os,sys,time,subprocess as sp,json,hashlib,random,socket,statistics as st,runpy
master=runpy.run_path('planlab/simulate.py')
u=master['u'];h=u.h
def read(d):
    return list(csv.DictReader(d.open()))
def results(d):
    q,=read(d/'timing.csv')
    cores=sorted(os.sched_getaffinity(0));assert len(cores)==16 and int(q['first_core'])==cores[0]
    a,p,b=map(int,(q['begin_ns'],q['prepared_ns'],q['done_ns']))
    assert a<p<b and (b-a)*1.e-6==float(q['full_ms']) and q['plan']==h.sha(d/'input.plan')
    assert q['exe']==h.sha(P('planO/client'))
    runs=[];last=0
    for j,e in enumerate(read(d/'events.csv'),1):
        idx,slot,t,y,v,z,n=[int(e[k])for k in ('idx','slot','start_ns','stop_ns','retry_ns','export_ns','points')]
        assert j==idx and 0<=slot<16 and p<=t<=y<=z<=b
        last=max(last,y)
        name=f'test_{j:03d}'
        wave,sha,count=h.export((d/(name+'.raw')).read_bytes())
        assert wave==(d/(name+'_tran.out')).read_bytes() and count==n
        x=dict(idx=j,row=j,slot=slot,hash=sha,points=n,arrival_ms=0.,start_ms=(t-a)*1.e-6,
               queue_ms=(t-a)*1.e-6,ng_ms=(y-t)*1.e-6,end_ms=(z-a)*1.e-6,response_ms=(z-a)*1.e-6,
               retried=bool(int(e['retry'])),failed_ms=(v-t)*1.e-6 if v else 0.,collected_ms=(z-y)*1.e-6,child_done_ms=(y-a)*1.e-6)
        h.times(d,x)
        assert x['points']==x['checked_points'] and x['no_solve']==0 and x['accepted_eta']==float(e['eta'])<=1.e-10
        runs.append(x)
    assert len(runs)==100 and int(q['points'])==sum(r['points']for r in runs)
    assert int(q['retries'])==sum(r['retried']for r in runs)
    flags=master['select']('tail15pDCcheck'if int(q['check'])else 'tail15pDC')['extra']
    r=dict(backend='front',clients=16,cards=0,n=100,route='dynamic',timing='all',comments='brace',extra=flags,
        cores=cores,host=socket.gethostname(),exe='client',exe_sha=q['exe'],service=None,service_sha=None,
        prep_ms=(p-a)*1.e-6,wall_ms=max(x['end_ms']for x in runs),full_ms=(b-a)*1.e-6,parsed_ms=min(x['start_ms']for x in runs),
        raw_done_ms=(last-a)*1.e-6,plan=q['plan'],runs=runs)
    r['teardown_ms']=r['full_ms']-r['wall_ms']
    (d/'result.json').write_text(json.dumps(r))
    return r
def main(path,repeats='5'):
    d=P(path);d.mkdir();meta=[];order=[]
    rng=random.Random(514612+sum(map(ord,socket.gethostname())))
    names=['stock','share','quick','native','checked']
    for b in range(int(repeats)):
        for name in rng.sample(names,len(names)):
            key=path+'_'+str(len(order))
            assert not P(key).exists()
            args=['bash','run-accelerated.sh']
            if name in ('native','checked'):
                args+=['native',key,'publicsrc/task2']+(['check']if name=='checked'else [])
            else:args+=['quick',key,'tail15pDC'if name=='quick'else name]
            start=time.perf_counter_ns()
            p=sp.run(args,stdout=sp.PIPE,stderr=sp.STDOUT)
            end=time.perf_counter_ns()
            assert not p.returncode,p.stdout.decode(errors='replace')[-1200:]
            sub=d/f'{len(order):03d}--{name}'
            P(key).rename(sub)
            (sub/'shell.log').write_bytes(p.stdout)
            meta.append(dict(block=b,host=socket.gethostname().split('.')[0],trial=sub.name,experiment=name,start_ns=start,end_ns=end,outer_ms=(end-start)*1.e-6))
            order.append((name,sub))
    for x,(name,sub)in zip(meta,order):
        if name in ('native','checked'):
            r=results(sub)
        else:r=json.loads((sub/'result.json').read_bytes())
        x.update(full_ms=r['full_ms'],outside_ms=x['outer_ms']-r['full_ms'])
        assert x['outside_ms']>0
    for file in ('001.sp','input.plan'):
        assert len({h.sha(path/file)for k,path in order if k in ('native','checked','quick')})==1
    with (d/'process.csv').open('w',newline='')as f:
        w=csv.DictWriter(f,list(meta[0]));w.writeheader();w.writerows(meta)
    u.report(d,order)
    for row in read(d/'summary.csv'):
        assert int(row['script'])==100
        if row['experiment']!='share':assert int(row['exact'])==100
    for name in names:print('CLI',name,round(st.median(x['outer_ms']for x in meta if x['experiment']==name),3))
    print('NATIVE_BENCH_OK',len(order))
if __name__=='__main__':main(*sys.argv[1:])
