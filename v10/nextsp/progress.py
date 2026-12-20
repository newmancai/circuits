"""Recompute four complete generated tables and extract Newton progress.
Diagnostic instrumentation only, never a performance trial. Rows are chosen
for the plots only. The solver receives all 100 rows and no case labels."""
from measure import *
def samples(data):
    work=0
    for m in re.finditer(r'NSTEP\s+(\d+)\s+(\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)',data):
        n,t,dt,order,it,rc,_,nfail,_=m.groups()
        work+=int(it)
        yield dict(k=int(n),time=float(t),dt=float(dt),origin=float(t)-float(dt),order=int(order),
                 it=int(it),failed=int(int(rc)!=0),recent=int(nfail),work=work)
def profile(tag,path):
    d=P(path);d.mkdir()
    method='p0_split-100_fan-1_regrid-8_div-16_ceiling-65536_logstep-1'
    # Two additional templates exercise early and late termination windows.
    tasks=[(1649126,27),(5167418,82),(7359714,39),(3520534,37),(3709821,18),(8756540,53)]
    rows=[];steps=[];meta=[]
    for seed,i in tasks:
        folder=d/str(seed);folder.mkdir()
        root=folder/'input'
        m=variation.derive(root,'mix',seed);meta.append(m)
        temp=path+'_x'
        _,t=launch(tag,method,temp,root)
        out=folder/'out'
        P(temp).rename(out)
        fn=f'test_{i:03d}'
        f=out/(fn+'.failed.log');retry=f.is_file()
        if not retry:f=out/(fn+'.log')
        data=list(samples(f.read_text(errors='replace')))
        assert data and data[0]['k']==1 and data[-1]['k']==len(data)
        for r in data:steps.append(dict(seed=seed,idx=i,**r))
        alarm=next((r for r in data if r['failed']and r['recent']>=3),None)
        if alarm:
            for horizon in [256,512,1024,2048,4096,8192,16384,32768,65536]:
                end=next((r for r in data if r['work']>=horizon+alarm['work']),None)
                if not end:break
                window=data[alarm['k']:end['k']]
                reached=end['origin']-alarm['origin']
                rows.append(dict(seed=seed,idx=i,retry=int(retry),horizon=horizon,
                   alarm_work=alarm['work'],alarm_origin=alarm['origin'],work=end['work'],total=data[-1]['work'],
                   progress_ns=reached*1e9,steps=len(window),failures=sum(r['failed']for r in window),
                   min_dt=min(r['dt']for r in window)))
        print('TRAJECTORY',seed,i,retry,data[-1]['work'],alarm,flush=True)
    (d/'manifest.json').write_text(json.dumps(meta,indent=1))
    save(d/'segments.csv',rows);save(d/'newton.csv',steps)
if __name__=='__main__':profile(*sys.argv[1:])
