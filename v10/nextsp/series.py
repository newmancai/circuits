"""Reproducible workflow, independent simulations on a live service.
Never caches waveforms or DC state across requests. See series_bench.py.
Usage: python3 nextsp/series.py TAG CUDA_DIR OUTPUT cpu|v2|gpu|overlap|auto CARDS INPUT_DIR ..."""
import sys,os,time,subprocess as sp,hashlib,re,json,socket
from pathlib import Path as P
from hybrid import Service,now
from measure import options,load,save,collect,sha
DEFAULT='p0_gpu-3_workers-100_poll-120_begin-8_rounds-94_nice-15_gate-3_direct-1'
ADAPTIVE='p0_gpu-3_workers-100_poll-120_begin-8_rounds-94_nice-15_gate-0_direct-1_pass-2_split-100_fan-1_width-32'
CPU='p0_split-100_fan-1'
def scope(root):
    """Advisory CPU/GPU selection only. Exact native schema validation
    and the in-process dependency test still happen for each request."""
    from expand import read_table
    _,ps,rows,_=read_table((P(root)/'public100.sp').read_bytes())
    k=ps.index('c_CM2')
    return len({tuple(map(float,row[:k]+row[k+1:]))for row in rows})
def run(tag,exe,path,method,cards,*inputs,arrival=(),arm=DEFAULT,client='p0',profile=None):
    d=P(path)
    cards=int(cards)
    if method not in ('v2','cpu','gpu','overlap','auto'):raise ValueError(method)
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,70}',str(d)):raise ValueError('use a new simple directory name')
    if len(os.sched_getaffinity(0))!=16:raise ValueError('bind this command to 16 physical cores')
    assert len(inputs) and len(inputs)<=4096 and 0<=cards<=8
    use=method in ('overlap','gpu')
    if use:assert cards>0
    if not arrival:arrival=[0.]*len(inputs)
    assert len(arrival)==len(inputs)and list(arrival)==sorted(arrival)and arrival[0]>=0
    if profile:assert len(profile)==len(inputs)
    sess=None;requests=[];d.mkdir(mode=0o700)
    t0=now();startup=stop=0.
    roots=[None]*len(inputs);unavailable=''
    if method=='auto':
        if any(arrival):raise ValueError('auto requires the submitted queue to be available')
        recover=os.getenv('NX_RECOVERY','0')
        if recover not in ('0','1'):raise ValueError('NX_RECOVERY=0 or 1')
        suffix='_regrid-6_div-16' if recover=='1' else ''
        arm,client=ADAPTIVE+suffix,CPU+suffix
        if len(inputs)>=8 and cards>0:
            roots=list(map(scope,inputs))
            use=sum(count>=32 for count in roots)>=8
            if not P(exe,'resident').is_file():
                use=False;unavailable='no resident binary'
    try:
        if use:sess=Service(str(P(exe)/'resident'),cards,d/'service.log',defer=method!='gpu')
        for j,root in enumerate(inputs):
            deadline=t0+int(arrival[j]*1e6)
            delay=deadline-now()
            if delay>0:time.sleep(delay*1e-9)
            try:
                on=bool(sess and sess.wait_ready(0) and (roots[j] is None or roots[j]>=32))
            except (RuntimeError,TimeoutError):
                if method!='auto':raise
                use=on=False;sess=None;unavailable='CUDA startup failed; see service.log'
            dispatch=now()
            policy=(arm if not profile else profile[j])if on else ('v2'if method=='v2'else client)
            env=options(policy)
            if on:env.update(sess.env())
            out=f'{path}_b{j:04d}'
            binary='single_cpu/simulate' if policy=='v2' else tag+'/simulate'
            pp=sp.run([binary,out,str(root)],env=env,stdout=sp.PIPE,stderr=sp.STDOUT)
            if pp.returncode:raise RuntimeError((pp.returncode,pp.stdout.decode(errors='replace')[-500:]))
            P(out,'run.log').write_bytes(pp.stdout)
            P(out).rename(d/f'b{j:04d}')
            done=now()
            requests.append(dict(batch=j,mode=method,backend=policy,devices=cards if on else 0,estimated_roots=roots[j],
                    input=str(root),arrival_ms=arrival[j],start_ms=(dispatch-t0)*1.e-6,
                    end_ms=(done-t0)*1.e-6,queue_ms=(dispatch-deadline)*1.e-6,service_ms=(done-dispatch)*1.e-6,
                    response_ms=(done-deadline)*1.e-6))
    finally:
        if sess is not None:
            stop=sess.close()
            startup=sess.startup
    end=now()
    for r in requests:
        out=d/f"b{r['batch']:04d}"
        t,=load(out/'timing.csv')
        assert float(t['eta'])<=1.e-10 and sha((out/'input.plan').read_bytes())==t['plan']
        r.update(full_ms=float(t['full_ms']),retry=int(t['retries']),eta=float(t['eta']),points=int(t['points']),plan=t['plan'])
    save(d/'requests.csv',requests)
    wall=(end-t0)*1.e-6
    summary=dict(host=socket.gethostname(),mode=method,n=len(inputs),gpu_batches=sum(r['devices']>0 for r in requests),
             cards=cards if use else 0,session_ms=wall,first_ms=requests[0]['end_ms'],
             ready_observed_ms=startup,shutdown_ms=stop,throughput=len(inputs)*1.e5/wall,
             cpu=sorted(os.sched_getaffinity(0)),arm=arm,candidate=tag,service=exe,unavailable=unavailable)
    (d/'session.json').write_text(json.dumps(summary,sort_keys=True,indent=2))
    print('SESSION',method,len(inputs),summary['gpu_batches'],round(wall,3),'ms',round(summary['throughput'],2),'cases/s',flush=True)
    return summary,requests
if __name__=='__main__':run(*sys.argv[1:])
