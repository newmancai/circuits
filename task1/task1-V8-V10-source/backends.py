"""Host-only and host + GPU open solver, all labelled separately from the solver on H200."""
from extended import *
from dispatch import use_host
def host_result(t):
    if not t.strip() or not t.strip().splitlines()[-1].startswith('SMALL_PASS'):
        return dict(status='failed',why=' | '.join(t.strip().splitlines()[-2:])[-230:])
    v=kv(t)
    assert 'FAIL' not in t
    tr=[kv(l) for l in t.splitlines() if l.startswith('ctrial ')]
    assert [int(q['i']) for q in tr]==list(range(-2,7))
    a=[float(q['ms']) for q in tr[2:]]
    c=[kv(l) for l in t.splitlines() if l.startswith('eta=')]
    assert len(c)==11 # cold, two warm-ups, seven samples, then a separate triangular solve
    q=dict(status='pass',io=med(a),first=float(v['first']),checks=len(c),trials=len(a),
           additional=float(v['additional']),lu=int(v['nnz']),useful=int(v['work']),
           front=int(v['front']),back_levels=int(v['back']),frontteams=int(v['frontteams']),backteams=int(v['backteams']))
    for k in ('eta','rel2','component'):
        assert all(math.isfinite(float(r[k])) for r in c)
        q[k]=max(float(r[k]) for r in c)
    assert q['eta']<=1.e-10 and q['rel2']<=1.e-6
    q['proxy']=q['io']+.005*q['first']
    assert abs(q['proxy']-float(v['proxy']))<1e-6 and abs(q['io']-float(v['io']))<1e-6
    return q
def combine_cpu(data,fields):
    groups=defaultdict(list)
    for r in data:groups[tuple(r[k] for k in fields)].append(r)
    out=[]
    for keys,v in sorted(groups.items()):
        h=dict(zip(fields,keys));h.update(avg(v))
        if h['valid']:
            for k in ('front','back_levels','frontteams','backteams','additional'):
                if all(k in r for r in v):h[k]=st.mean(med(r[k] for r in v if r['node']==n) for n in nodes)
            h.update(proxy_min=min(r['proxy'] for r in v),proxy_max=max(r['proxy'] for r in v))
            if h['case'] in targets:
                h['target']=targets[h['case']]
                h['factor']=h['target']/h['proxy']
        out.append(h)
    return out
def pilot():
    result=[]
    for n in nodes:
        for stage in ['cpupilot','probe2']:
            with archive(n,stage) as z:
                assert 'FINISHED' in load(z,stage+'.out')
                for entry in z:
                    if not entry.name.endswith('.log') or '--' not in entry.name or '--ck' in entry.name:continue
                    c,opt=Path(entry.name).stem.split('--',1)
                    t=load(z,entry.name)
                    result.append(dict(node=n,stage=stage,case=c,variant=opt,**host_result(t)))
    save_var('host_diagnostics.csv',combine_cpu(result,['stage','case','variant']))
    save_var('host_trials.csv',result)
def verify_policy():
    data=[];index=Counter()
    for node in nodes:
        with archive(node,'mix') as z:
            assert 'FINISHED' in load(z,'mix.out')
            with tarfile.open(fileobj=io.BytesIO(extract(z,'combo/src.tgz'))) as sub:
                for line in load(z,'combo/inputs').splitlines():
                    h,name=line.split()
                    assert h==digest(extract(sub,name))==digest(Path(name).read_bytes())
            for line in load(z,'mix/index.jsonl').splitlines():
                r=json.loads(line)
                assert r['node']==node
                log=extract(z,r['log'])
                assert digest(log)==r['hash']
                t=log.decode('utf8','replace')
                q=host_result(t) if r['backend']=='cpu' else info(t)
                assert (q['status']=='pass')==(r['rc']==0)
                if q['status']=='pass':assert q['trials']==7
                data.append(dict(**r,**q))
                index[node,r['case'],r['backend'],r['sequence'],r['rep']]+=1
    need=set()
    for d in source+follow:
        c=d['case']
        host=use_host(int(d['n']),int(d['mtx_entries']),d['type']=='symmetric')
        if c not in targets and not host:continue
        for n,s in product(nodes,('static','scaled','perturb')):
            for i in range(3 if s=='static' and c in targets else 1):
                need.add((n,c,'cpu' if host else 'gpu',s,i))
    assert need==set(index) and max(index.values())==1
    report=combine_cpu(data,['case','sequence','backend'])
    save_var('mixed_trials.csv',data)
    save_var('mixed_policy.csv',report)
    for r in report:
        if r['case'] in targets and r['sequence']=='static':
            print(r['case'],r['backend'],*[round(r.get(k,-1),5) for k in ('io','proxy','proxy_min','proxy_max','target','factor')])
    print(len(data),'mixed policy trials',Counter((x['sequence'],x['backend'],x['valid']) for x in report))
if __name__=='__main__':pilot();verify_policy()
