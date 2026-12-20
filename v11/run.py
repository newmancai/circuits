"""Mixed-deck wall clock. Outputs are ngspice binary RAW, one file per circuit."""
from pathlib import Path
import argparse, concurrent.futures as cf, os, hashlib, json, re, subprocess, time, sys, queue
import tempfile
root = Path.cwd()
w = root / 'work'
examples = w / 'ngspice-47/examples/klu/Circuits'
tech = examples / 'technology/45nm_HP.pm'
base = 'c432 c499 c880 c1355 c1908 c2670 c3540 c5315 c6288 c7552'.split()
def path(name):
    return examples / '85' / name.split('_')[0] / (name + '.net')
def prepare(name, dest, stop):
    s = path(name).read_text()
    s, n = re.subn('(?im)^\\.include\\s+.*45nm_HP.pm[ \\t]*$', '.include "'+str(tech)+'"', s)
    assert n==1
    # Select exactly the signals requested by .print, preserving binary precision.
    s, n = re.subn('(?im)^\\.print\\s+tran\\s+', '.options klu\n.save ', s)
    assert n==1
    if stop:
        s,n = re.subn('(?im)^\\.tran\\s+1ps\\s+1ns', '.tran 1ps '+stop, s)
        assert n==1
    dest.mkdir(parents=True)
    (dest/'input.sp').write_text(s)
def roster(names):
    return [y for x in names for y in (base if x=='all' else [s+'_ann' for s in base if path(s+'_ann').is_file()] if x=='ann' else [x])]
def run(a,resident_path=None):
    names=roster(a.names)
    if any(n not in roster(['all','ann']) for n in names):
        raise ValueError("Use original ISCAS-85 circuit identifiers")
    assert len(set(names))==len(names)
    cores=sorted(os.sched_getaffinity(0))
    lanes=a.jobs
    assert lanes<=len(cores)
    out=w/'runs'/a.label
    out.mkdir(parents=True,exist_ok=False)
    start=time.perf_counter()
    shared=tempfile.NamedTemporaryFile(dir='/dev/shm',prefix='ng11-') if a.mode!='stock' and not resident_path else None
    q=queue.Queue()
    order=list(range(len(names)))
    if a.plan=='cells':
        order.sort(key=lambda i: -len(re.findall(rb'(?im)^x',path(names[i]).read_bytes())))
    for i in order: q.put(i)
    env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',LC_ALL='C')
    if shared: env['V11_PATH']=shared.name
    if resident_path:env['V11_PATH']=resident_path
    service=None
    suffix='-compact' if a.compact else ''
    if a.mode=='gpu' and not resident_path:
        assert len(cores)>lanes and lanes<=12
        service=subprocess.Popen(['taskset','-c',str(cores[lanes]),w/('service'+suffix),str(lanes),str(a.batch),str(a.wait)],cwd=out,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        if service.stdout.readline().strip()!='READY':raise RuntimeError('GPU service startup failed')
    ready=time.perf_counter()-start
    now=lambda:time.perf_counter()-start
    results=[]
    def worker(k):
        os.sched_setaffinity(0,{cores[k]})
        st=iter(range(k,len(names),lanes))
        while True:
            try: i=next(st) if a.plan=='static' else q.get_nowait()
            except (StopIteration,queue.Empty): return
            name=names[i]
            dest=out/name
            t=now()
            prepare(name,dest,a.stop)
            cfg=dict(env,V11_LANE=str(k),V11_MODE=a.mode)
            with (dest/'log').open('wb') as f:
                p=subprocess.run([w/('orig' if a.mode=='stock' else 'client'+suffix),'-n','-b','-r','data.raw','input.sp'],cwd=dest,env=cfg,stdout=f,stderr=subprocess.STDOUT,timeout=600)
            end=now()
            results.append(dict(name=name,idx=i,lane=k,start=t,end=end,elapsed=end-t,rc=p.returncode))
            print(a.label,k,name,round(end-t,4),p.returncode,flush=True)
    try:
        with cf.ThreadPoolExecutor(max_workers=lanes) as pool: list(pool.map(worker,range(lanes)))
    finally:
        if service:
            service.stdin.close()
            if service.wait(timeout=30):raise RuntimeError('GPU failure')
        if shared: shared.close()
    wall=now()
    results.sort(key=lambda r:r['idx'])
    doc=dict(args=vars(a),cores=cores,wall=wall,ready=ready,results=results)
    (out/'run.json').write_text(json.dumps(doc,indent=1))
    for r in results:
        case=out/r['name']
        if r['rc'] or not (case/'data.raw').exists() or 'aborted' in (case/'log').read_text(errors='replace').lower():
            raise RuntimeError(f"Failed simulation in {case}")
    print('WALL',a.label,wall,flush=True)
    return doc
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('label')
    p.add_argument('names',nargs='+')
    p.add_argument('--jobs',type=int,default=4)
    p.add_argument('--mode',default='stock',choices=['stock','local','shared','gpu'])
    p.add_argument('--batch',type=int,default=12)
    p.add_argument('--compact',action='store_true')
    p.add_argument('--wait',type=int,default=0)
    p.add_argument('--stop',default='')
    p.add_argument('--plan',choices=['static','fifo','cells'],default='fifo')
    run(p.parse_args())
