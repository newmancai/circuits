"""Validate real NGSPICE data and process every frame, not just the last solution."""
from report import *
def check_inputs():
    idx={}
    for r in rows('trajectories/index.csv'):
        c=r['case'];root=Path('trajectories')
        raw=(root/(c+'.frames.gz')).read_bytes()
        assert digest(raw)==r['gzip_sha256'] and digest(gzip.decompress(raw))==r['frames_sha256']
        steps=root/(c+'.steps.csv')
        assert digest(steps.read_bytes())==r['steps_sha256']
        q=rows(steps)
        assert len(q)==int(r['frames'])
        assert len(set(h['instance'] for h in q))==int(r['instances'])
        idx[c]=q
    assert len(idx)==3 and sum(map(len,idx.values()))==2279
    return idx
def replay():
    calls=check_inputs()
    out=[]
    for node in nodes:
        with archive(node,'transit') as z:
            assert 'FAIL' not in load(z,'transit.out')
            for m in z:
                if not m.name.startswith('transit/') or not m.name.endswith('.log'):continue
                c,method,rep=Path(m.name).stem.split('--')
                s=load(z,m.name)
                demand=calls[c]
                assert 'COMPLETE frames='+str(len(demand)) in s and 'FAIL' not in s
                check=[kv(l) for l in s.splitlines() if l.startswith('frame ')]
                assert len(check)==len(demand)
                for ix,(v,w) in enumerate(zip(check,demand)):
                    assert v['instance']==w['instance'] and int(v['i'])==ix
                    assert 0<=float(v['eta'])<=1.e-10 and 0<=float(v['rel2'])<=1.e-6
                u=[float(v['ms'])*1000 for v in check]
                assert all(v>0 and math.isfinite(v) for v in u)
                first=float(kv(next(l for l in s.splitlines() if l.startswith('initial ')))['ms'])
                r=dict(node=node,case=c,method=method,rep=rep,frames=len(check),first_ms=first,
                    warm_total_ms=math.fsum(u)/1000,median_us=med(u),mean_us=st.mean(u),
                    p95_us=sorted(u)[math.ceil(.95*len(u))-1],first_plus_rest_ms=first+math.fsum(u[1:])/1000,
                    max_eta=max(float(v['eta']) for v in check),max_rel2=max(float(v['rel2']) for v in check),
                    max_component=max(float(v['component']) for v in check))
                if method=='v10':
                    v=kv(next(l for l in s.splitlines() if l.startswith('checks ')))
                    assert int(v['calls'])==len(check)+3
                    r.update(corrections=int(v['corrections']),above_guard=int(v['above']))
                out.append(r)
    assert len(out)==126
    save_var('ngspice_processes.csv',out)
    groups=[]
    for c in calls:
        for m in ['v10','cu10g','cu10','klu','ck1','ck1f','ck8']:
            v=[r for r in out if r['case']==c and r['method']==m]
            assert set((r['node'],r['rep']) for r in v)==set(product(nodes,'012'))
            r=dict(case=c,method=m,instances=len(set(x['instance'] for x in calls[c])),frames=len(calls[c]))
            for k in 'first_ms warm_total_ms median_us mean_us p95_us first_plus_rest_ms'.split():
                r[k]=st.mean(med(x[k] for x in v if x['node']==node) for node in nodes)
            for k in 'max_eta max_rel2 max_component'.split():r[k]=max(x[k] for x in v)
            r['mean_us_min']=min(x['mean_us'] for x in v)
            r['mean_us_max']=max(x['mean_us'] for x in v)
            if m=='v10':r.update(corrections=sum(x['corrections'] for x in v),above_guard=sum(x['above_guard'] for x in v))
            groups.append(r)
    save_var('ngspice.csv',groups)
    print('Validated',sum(x['frames'] for x in out),'warm solves from',len(out),'processes.')
if __name__=='__main__':replay()
