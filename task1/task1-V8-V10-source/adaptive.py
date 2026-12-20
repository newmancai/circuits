"""Post-freeze diagnostics. No rows are substituted into methods.csv."""
from experiments import *
def info(t):
    extra={}
    if not t:return dict(status='empty')
    v=kv(t)
    better=attempt(t)
    if 'replanned ' in t:
        for k in 'lu useful levels blocks nodes targets stored rect bytes padded'.split():
            if k in v:better[k]=int(v[k])
    for prefix,fields in [('chosen ',['id','depth','score','basetime','elapsed']),
                          ('extension ',['cluster','suffix','pair']),('coefficient ',['mode'])]:
        s=next((l for l in t.splitlines() if l.startswith(prefix)),'')
        x=kv(s)
        for f in fields:
            if f in x:extra[prefix.strip()+'_'+f]=float(x[f])
    if 'retry pivot=' in t:
        extra.update(retry=int(v['pivot']),wasted_ms=float(v['spent']),replan_ms=float(v['elapsed']))
    return {**better,**extra}
def avg(data):
    h=dict(attempts=len(data),passed=sum(x['status']=='pass' for x in data))
    h['valid']=int(h['passed']==len(data) and len(set(x['node'] for x in data))==2)
    if not h['valid']:return h
    for k in columns+['chosen_id','chosen_depth','chosen_elapsed','extension_suffix','coefficient_mode','retry','wasted_ms','replan_ms']:
        if not all(k in x for x in data):continue
        if k in ('eta','rel2','component'):h[k]=max(float(x[k]) for x in data)
        elif k in ('calls','corrections','above_target'):h[k]=sum(int(x[k]) for x in data)
        else:h[k]=st.mean(med(float(x[k]) for x in data if x['node']==n) for n in nodes)
    h.update(io_min=min(x['io'] for x in data),io_max=max(x['io'] for x in data))
    return h
def aggregate_rows(data,tags):
    k=defaultdict(list)
    for r in data:k[tuple(r[f] for f in tags)].append(r)
    return [dict(**dict(zip(tags,key)),**avg(v)) for key,v in sorted(k.items())]
def diagnostics():
    data=[];cand=[]
    for node in nodes:
        for stage in ['newpilot','rhsplus','bp']:
            with archive(node,stage) as z:
                assert load(z,stage+'.out').rstrip().endswith('FINISHED')
                for entry in z:
                    if not entry.name.endswith('.log') or not entry.name.startswith(stage+'/') or '--' not in entry.name:continue
                    c,option,i=Path(entry.name).stem.split('--')
                    t=load(z,entry.name)
                    if stage=='rhsplus':assert 'rhs format=provided' in t
                    data.append(dict(node=node,exp=stage,case=c,variant=option,rep=int(i),**info(t)))
                    if i=='0' and option in ('base','main','dual'):
                        for l in t.splitlines():
                            if l.startswith('model '):cand.append(dict(node=node,exp=stage,case=c,variant=option,**kv(l)))
    save_var('adaptive_processes.csv',data)
    save_var('predictions.csv',cand)
    sel=[r for r in data if r['exp']!='rhsplus']
    save_var('adaptive_controls.csv',aggregate_rows(sel,['exp','case','variant']))
    real=[r for r in data if r['exp']=='rhsplus' and not r['variant'].startswith('rounded')]
    assert len(real)==216
    save_var('adaptive_rhs.csv',aggregate_rows(real,['case','rep','variant']))
    check=[r for r in data if r['exp']=='rhsplus' and r['variant'].startswith('rounded')]
    assert len(check)==12
    save_var('quad_comparison.csv',check)
def longklu():
    data=[]
    for n in nodes:
        with archive(n,'longcpu') as z:
            t=load(z,'longcpu/klu.log')
            assert t.strip().endswith('KLU_PASS') and 'FAIL' not in t
            result=[kv(l) for l in t.splitlines() if l.startswith('Ktrial ')]
            assert [int(y['it']) for y in result]==list(range(-2,7))
            checks=[kv(l) for l in t.splitlines() if l.startswith('eta=')]
            assert len(checks)==10
            worst={k:max(float(r[k]) for r in checks) for k in ('eta','rel2','component')}
            assert worst['eta']<=1.e-10 and worst['rel2']<=1.e-6
            data.append(dict(node=n,first_ms=kv(t)['first'],**{k:med(float(r[k]) for r in result[2:]) for k in ('ms','rf','solve_ir')},**worst))
    save('kluir.csv',data)
if __name__=='__main__':diagnostics();longklu()
