"""Measure a fresh Bash launcher and Python process for every simulation."""
from pathlib import Path as P
import os,sys,runpy,time,subprocess as sp,random,csv,json,socket
def main(path,repeats='5',mode='shell'):
    d=P(path);d.mkdir()
    assert len(os.sched_getaffinity(0))==16
    args=runpy.run_path('planlab/simulate.py')
    u=args['u']
    names=['stock','share','kf','tail15pDC']
    full=args['spec']['choices']()
    for name in names+['snapshot','H','HDC','tailDC','tailDCcheck','tail','tail15p','flowDC','flow15pDC','tail15pcheck','tail15pDCcheck']:
        assert full[name]==args['select'](name),name
    records=[];order=[]
    assert mode in ('shell','mixed')
    if mode=='mixed':names+=['full_'+k for k in names]
    rng=random.Random((391025 if mode=='mixed'else 676829)+sum(map(ord,socket.gethostname())))
    for block in range(int(repeats)):
        for name in rng.sample(names,len(names)):
            t=f'{len(order):03d}--{name}';key=path+'_'+str(len(order))
            assert not P(key).exists()
            what='quick' if mode=='mixed'and not name.startswith('full_')else 'simulate'
            begin=time.perf_counter_ns()
            p=sp.run(['bash','run-accelerated.sh',what,key,name.removeprefix('full_')],stdout=sp.PIPE,stderr=sp.STDOUT)
            elapsed=(time.perf_counter_ns()-begin)/1.e6
            print(p.stdout.decode(errors='replace').splitlines()[-1],flush=True)
            assert not p.returncode,p.stdout.decode(errors='replace')[-1000:]
            if what=='quick':assert b'VERIFIED_CLIENT'in p.stdout
            folder=d/t
            P(key).rename(folder)
            (folder/'shell.log').write_bytes(p.stdout)
            r=json.loads((folder/'result.json').read_bytes())
            assert elapsed>=r['full_ms']>0
            records.append(dict(block=block,host=socket.gethostname().split('.')[0],trial=t,experiment=name,
                outer_ms=elapsed,full_ms=r['full_ms'],outside_ms=elapsed-r['full_ms']))
            order.append((name,folder))
    with (d/'process.csv').open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    u.report(d,order)
    print('LAUNCH_OK',len(records))
if __name__=='__main__':main(*sys.argv[1:])
