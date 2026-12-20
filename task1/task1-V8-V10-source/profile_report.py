"""Join clean Nsight graph-node durations to a separate %smid diagnostic.
Only join if graph order, CTA grid and structural plan agree. The number
of distinct SMs touched is NOT hardware occupancy or a utilization counter.
"""
from metrics import *
from collections import defaultdict,Counter
import sqlite3,struct,tempfile
def read_db(z,stem):
    raw=z.extractfile(stem+'.sqlite').read()
    q="""select k.start,k.end,k.gridX,k.blockX,s.value,k.registersPerThread,k.staticSharedMemory,k.graphId
         from CUPTI_ACTIVITY_KIND_KERNEL k join StringIds s on s.id=k.shortName order by k.start"""
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/'profile.sqlite';f.write_bytes(raw)
        db=sqlite3.connect(f.as_uri()+'?mode=ro&immutable=1',uri=True)
        try:return db.execute(q).fetchall()
        finally:db.close()
def stats(z,stem):
    sm=load(z,stem+'.sm');raw=load(z,stem+'.log')
    assert 'PASS version=' in sm and 'PASS version=' in raw
    ident=Path(stem).name
    for prefix in ('shape ','layout '):
        assert next(l for l in sm.splitlines() if l.startswith(prefix))==next(l for l in raw.splitlines() if l.startswith(prefix)),ident
    resources={};samples=defaultdict(list)
    for l in sm.splitlines():
        if l.startswith('placement '):
            x=kv(l);samples[int(x['run'])].append(x)
    for l in raw.splitlines():
        if l.startswith('resource '):
            x=kv(l);resources[x['kernel']]=x
    sms=int(resources['panel']['sms'])
    orig=read_db(z,stem)
    rows=[r for r in orig if r[-1] is not None]
    graphID=Counter(r[-1] for r in rows).most_common(1)[0][0]
    rows=[r for r in rows if r[-1]==graphID]
    n=len(samples[-1])
    assert n>0 and len(rows)==n*len(samples),(stem,n,len(samples),len(rows))
    # The first run is cold. The following graph launches are separated
    # by synchronization and verification. No eager event probe is used.
    graphs=[rows[i:i+n] for i in range(n,len(rows),n)]
    size=defaultdict(list)
    for g in graphs:
        for i,r in enumerate(g):
            assert r[2:7]==graphs[0][i][2:7]
    for x in struct.iter_unpack('11i',z.extractfile(stem+'.bin').read()):
        size[x[4]].append(x)
    single=defaultdict(list)
    profile=[]
    assert len(graphs)>=3
    for i,r in enumerate(graphs[0]):
        measures=[samples[k][i] for k in sorted(samples) if k>=0]
        assert all(int(m['ctas'])==r[2] and int(m['ix'])==i and int(m['touched'])<=sms for m in measures),(i,r,measures)
        l=int(measures[0]['level'])
        kernel=r[4]
        op=measures[0]['op']
        assert ((op=='back' and 'back' in kernel.lower()) or
                (op=='update' and 'update' in kernel.lower()) or
                (op=='panel' and 'panel' in kernel.lower()) or
                (op in ('wide','residual') and 'check' in kernel.lower()) or
                (op=='merge' and 'merge' in kernel.lower()) or
                (op in ('norm','input') and any(x in kernel.lower() for x in ('norm','input')))),(kernel,op)
        key={'ownerPanel':'ownerPanel2','singleUpdate':'singleAtomic'}.get(kernel,kernel)
        if kernel=='checkRows':key='wideCheck' if op=='wide' else 'residualCheck'
        if op=='wide' and any(m['op']=='merge' for m in samples[-1]):key='splitCheck'
        if key in resources and int(resources[key]['regs'])==r[5]:ceil=float(resources[key]['ceiling'])
        else:ceil=''
        touched=med([int(m['touched']) for m in measures])
        t=med([(g[i][1]-g[i][0])/1000 for g in graphs])
        row=dict(case=ident,ix=i,kernel=kernel,phase=op,level=l,nodes=len(size[l]),pivots=sum(x[1] for x in size[l]),
          w=max((x[3] for x in size[l]),default=0),m=max((x[2] for x in size[l]),default=0),
          kernel_us=t,ctas=r[2],threads=r[3],regs=r[5],shared=r[6],sms=sms,touched=touched,
          touched_min=min(int(m['touched']) for m in measures),touched_max=max(int(m['touched']) for m in measures),
          cta_effective_sms=med([r[2]*r[2]/int(m['square']) for m in measures]),occupancy_ceiling=ceil)
        single[kernel].append(row);profile.append(row)
    total=sum(r['kernel_us'] for r in profile)
    # Aggregate time = sum of slot medians. Also retain the observed median
    # of sums and the wall span of the refactor and solve graph.
    sums=[sum(r[1]-r[0] for r in g)/1e6 for g in graphs]
    spans=[(g[-1][1]-g[0][0])/1e6 for g in graphs]
    single['all']=profile;summary=[]
    for name,v in single.items():
        us=sum(r['kernel_us'] for r in v)
        low=sum(r['kernel_us'] for r in v if r['touched']<sms/4)
        count=sum(r['kernel_us']*r['touched'] for r in v)/us
        summary.append(dict(case=ident,kernel=name,launches=len(v),ms=us/1e3,share=us/total,
            time_weighted_sms=count,sm_fraction=count/sms,under_quarter=low/us,
            median_sum_ms=med(sums) if name=='all' else '',median_span_ms=med(spans) if name=='all' else ''))
    return summary,profile
def aggregate(paths,tag):
    summary=[];details=[]
    for fn in paths:
        with tarfile.open(fn) as z:
            for name in sorted(m.name[:-3] for m in z if m.name.endswith('.sm')):
                s,d=stats(z,name)
                for r in s+d:r['archive']=fn
                summary+=s;details+=d
    save(tag+'_kernels.csv',summary);save(tag+'_levels.csv',details)
    return summary
if __name__=='__main__':
    for k in aggregate(sys.argv[2:],sys.argv[1]):
        print(k['case'],k['kernel'],k['launches'],*[round(k[x],3) for x in ('ms','share','time_weighted_sms','under_quarter')])
