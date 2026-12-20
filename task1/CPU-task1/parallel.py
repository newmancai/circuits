"""Concurrent independent copies, eight processes with separate factors, timed after warmup."""
import os,subprocess,sys,statistics,json,math,re
from pathlib import Path
name=sys.argv[1]
s=sys.argv[2]
count=8
workers=[]
def read(p,needle):
    lines=[]
    while True:
        l=p.stdout.readline()
        if not l:raise RuntimeError(lines[-5:])
        lines.append(l.rstrip())
        if l.startswith(needle):return lines
try:
    for i in range(count):
        workers.append(subprocess.Popen(['taskset','-c',str(64+i),'./bench',name+'.mtx','keep',s,'1'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=dict(os.environ,WORKER="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")))
    for p in workers:read(p,"READY")
    size=2
    for i in range(-1,5):
        for p in workers:
            p.stdin.write(str(size)+'\n');p.stdin.flush()
        data=[read(p,"batch ") for p in workers]
        bounds=[list(map(float,x[-1].split()[1:])) for x in data]
        duration=max(t[1] for t in bounds)-min(t[0] for t in bounds)
        skew=max(t[0] for t in bounds)-min(t[0] for t in bounds)
        errors=[float(re.search('rel2=([0-9.e+-]+)',x[-2])[1]) for x in data]
        assert max(errors)<=1e-6 and duration>0
        if i<0:
            size=min(3000,max(2,math.ceil(0.11*size/duration)))
            continue
        print(json.dumps(dict(case=name,backend=s,workers=count,trial=i,worker_steps=size,ms_per_system=duration*1000/(size*count),systems_s=size*count/duration,start_skew_ms=skew*1000,max_rel2=max(errors),bounds=bounds)),flush=True)
    for p in workers:p.stdin.close()
    for p in workers:read(p,"PASS");assert p.wait()==0
finally:
    for p in workers:
        if p.poll() is None:p.terminate()
