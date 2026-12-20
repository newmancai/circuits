"""Reference sensitivity. Default stock, archived reference and a strict candidate
are compared to independently integrated, tighter, finer unmodified NGSPICE runs.
These controls are cross-checks, never assumed to be ground truth."""
from measure import *
from concurrent.futures import ThreadPoolExecutor
from rescue_lab import runone
from compare import interp
def checks(ref,b):
    st=waves.metrics(ref,b)
    return {k:st[k] for k in ['mae','corr','uniform_mae','uniform_corr','peak','golden_points','points']}
def bench(out,baseline,accelerated):
    d=P(out);d.mkdir()
    assert len(os.sched_getaffinity(0))==16
    z=[];phase=[]
    def get(i):
        work=d/f'sample{i:03d}';work.mkdir()
        f=P(baseline)/f'{i:03d}.sp'
        n=f'test_{i:03d}_tran.out'
        src={'stock':(P(baseline)/n).read_bytes(),'accelerated':(P(accelerated)/n).read_bytes(),
             'archived':(P('publicsrc/task2/golden')/n).read_bytes()}
        assert src['stock']==src['accelerated']
        params=[]
        for k in ['trap5','gear5']:
            q=runone(('-',work,f,k,40))
            assert q['status']==0,(i,q)
            src[k]=(work/k/'wave.out').read_bytes()
            params.append({**q,'case':i})
        pairs=[]
        for a,b in [('gear5','trap5'),('gear5','stock'),('gear5','archived'),('trap5','stock'),
                    ('trap5','archived'),('archived','stock'),('archived','gear5')]:
            pairs.append(dict(case=i,reference=a,test=b,**checks(src[a],src[b])))
        ts=[50.e-6*k/4096 for k in range(4097)]
        vals={}
        for k,buf in src.items():
            time,x,u=waves.text(buf)
            vals[k]=interp(time,x,ts)
        bins=[]
        for j in range(10):
            region=[q for q,t in enumerate(ts) if int(t/5.e-6)==j]
            for k in ['archived','stock','trap5']:
                e=[abs(vals[k][q]-vals['gear5'][q])for q in region]
                bins.append(dict(case=i,signal='v_out',test=k,start_us=j*5,end_us=(j+1)*5,
                                sum_abs=sum(e),count=len(e),peak=max(e)))
        return pairs,params,bins
    with ThreadPoolExecutor(max_workers=16)as pool:
        results=list(pool.map(get,range(1,101)))
    for k,basename in enumerate(['metrics','controls','regions']):
        save(d/(basename+'.csv'),[q for item in results for q in item[k]])
    print('FIDELITY 100')
if __name__=='__main__':bench(*sys.argv[1:])
