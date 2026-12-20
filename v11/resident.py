"""One live compact GPU service, four consecutive waves of fresh processes."""
import tempfile,subprocess,os,time,csv,argparse
from run import w,run
from audit import table,signals,compare
def main():
    cpus=sorted(os.sched_getaffinity(0))
    if len(cpus)!=5:raise RuntimeError("bind to 5 cores")
    names=['c432','c880','c499','c1355']
    out=w/'resident'
    out.mkdir()
    before=time.perf_counter()
    docs=[]
    with tempfile.NamedTemporaryFile(dir='/dev/shm') as shared:
        service=subprocess.Popen(['taskset','-c',str(cpus[4]),w/'service-compact','4','4','0'],cwd=out,
                       env=dict(os.environ,V11_PATH=shared.name),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        if service.stdout.readline().strip()!='READY':raise RuntimeError('CUDA startup')
        startup=time.perf_counter()-before
        try:
            for i in range(4):
                args=argparse.Namespace(label=f'warm{i}',mode='gpu',compact=True,names=names,plan='fifo',jobs=4,batch=4,wait=0,stop='')
                docs.append(run(args,shared.name))
        finally:
            service.stdin.close()
            if service.wait(timeout=30):raise RuntimeError('service failure')
    wall=time.perf_counter()-before
    rows=[]
    for i,doc in enumerate(docs):
        d=w/'runs'/doc['args']['label']
        errors=[compare(signals(w/'runs/ref'/name/'data.raw'),signals(d/name/'data.raw'))for name in names]
        count=sum(int((d/name/'metrics').read_text().split()[-1]) for name in names)
        assert count>0
        rows.append(dict(index=i,wall=doc['wall'],peak_V=max(e['max_V']for e in errors),rows=count,startup_s=startup,session_s=wall))
    with (out/'service.csv').open()as f:
        m=next(csv.DictReader(f))
        assert int(m['rows'])==sum(t['rows']for t in rows) and int(m['mixed_requests'])>0
    table(out/'warm.csv',rows)
if __name__=='__main__':main()
