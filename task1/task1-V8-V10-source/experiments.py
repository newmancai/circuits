"""Supplementary diagnostics. Nothing here replaces the frozen primary runs."""
from report import *
from collections import defaultdict
from profile_report import aggregate,read_db
from read_exp import logs
def attempt(t):
    if not t.strip():return dict(status='empty')
    last=t.strip().splitlines()[-1]
    if last.startswith('PASS') and 'FAIL' not in t:
        info=parse(t)
        return dict(status='pass',**info)
    f={'status':'failed','why':' | '.join(t.strip().splitlines()[-2:])[-260:]}
    for k in ('lu','useful','levels','eta','rel2','component','factor_slots','prefix','swaps'):
        if k in kv(t):f[k]=kv(t)[k]
    return f
def variants():
    out=[]
    for tag in ('pilot','tune','trialorder','grouped','guard','split','standalone','rank','devcheck'):
        for x in logs(tag):
            name=x['label']
            if tag=='pilot' and not name.startswith(('cmp-','ab-','ncu')):continue
            if tag=='trialorder' and name.startswith('cu-'):continue # those builds only applied ACC_METHOD to cu08
            if tag=='split' and name.startswith(('G2_circuit-a','ASIC_100k-a')):continue # no effect on frozen CKTSO order
            out.append({'experiment':tag,**x})
    save_var('development.csv',out)
    candidates=[]
    for nd in nodes:
        with archive(nd,'rank') as z:
            for m in z:
                if not m.name.startswith('rank/') or '-alt' not in m.name or not m.name.endswith('.log'):continue
                case=Path(m.name).stem.split('-')[0]
                t=load(z,m.name)
                candidate=kv(next(l for l in t.splitlines() if l.startswith('candidate ')))
                v=parse(t)
                candidates.append(dict(case=case,node=nd,alt=int(candidate['id']),estimate=float(candidate['estimate']),
                    core_slots=candidate['nnz'],core_products=candidate['work'],core_levels=candidate['depth'],
                    total_slots=int(v['lu']),total_levels=int(v['levels']),total_products=int(v['useful']),
                    io=v['io'],resident=v['resident'],first=v['first'],proxy=v['proxy'],IR=int(v['corrections'])))
    save('candidate_orders.csv',sorted(candidates,key=lambda k:(k['case'],k['alt'])))
    with tarfile.open('condition.tgz') as t,archive('g0011','accuracy') as acc:
        check=[]
        for c in ['twotone','pre2']:
            cks={int(kv(l)['trial']):kv(l) for l in load(t,'condition/'+c+'.log').splitlines() if l.startswith('rounded ')}
            test=load(acc,'accuracy/'+c+'-ir-auto-0-perturb.log')
            v=parse(test)
            assert v['corrections']>=v['calls']
            rel=[float(kv(l)['rel2']) for l in test.splitlines() if l.startswith('eta=')]
            for l in test.splitlines():
                if l.startswith('rounded_check'):
                    a=kv(l);ix=int(a['trial']);h=cks[ix]
                    check.append(dict(case=c,trial=ix,cpu_vs_manufactured=h['rel'],cpu_component=h['component'],
                          gpu_ir_vs_manufactured=a['to_manufactured'],gpu_ir_vs_cpu=rel[1+(ix+2)*2],
                          resident_gpu_ir_vs_cpu=rel[2+(ix+2)*2]))
        save('rounded_rhs.csv',check)
def library_profile():
    out=[]
    with tarfile.open('cureplay.tgz') as z:
        for path in z:
            if not path.name.endswith('.sqlite'):continue
            c,mode=Path(path.name).stem.rsplit('-',1)
            raw=load(z,path.name[:-7]+'.log')
            assert '\nPASS\n' in raw
            records=read_db(z,path.name[:-7])
            groups=defaultdict(list)
            for rec in records:groups[rec[4]].append(rec)
            total=sum(r[1]-r[0] for r in records)
            groups['all']=records
            for kernel,v in groups.items():
                duration=sum(r[1]-r[0] for r in v)
                out.append(dict(case=c,mode=mode,kernel=kernel,launches=len(v),ms=duration/1e6,
                      share=duration/total,grid_min=min(r[2] for r in v),grid_max=max(r[2] for r in v),
                      span_ms=(max(r[1] for r in v)-min(r[0] for r in v))/1e6 if kernel=='all' else ''))
    save('cudss_kernels.csv',sorted(out,key=lambda r:(r['case'],r['mode'],-r['ms'])))
def sessions():
    data=[]
    for nd in nodes:
        with archive(nd,'session') as z:
            for m in z:
                if not m.name.endswith('.log') or not m.name.startswith('session/'):continue
                t=load(z,m.name);lines=t.splitlines()
                assert lines[-1].startswith('SESSION ')
                boot=kv(lines[0]);cost=float(boot['cost']);n=int(boot['count'])
                splits=re.split(r'(?m)^begin \d+\n',t)[1:]
                assert len(splits)==n
                for slot,body in enumerate(splits):
                    detail=body.split('\nfinished ')[0]
                    case=Path(kv(detail.splitlines()[0])['matrix']).stem
                    info=parse(detail)
                    data.append(dict(case=case,node=nd,group=n,rep=m.name,slot=slot,context=cost,after_context_first=info['first'],
                      io=info['io'],shared_proxy=info['proxy']+.005*cost/n,eta=info['eta'],rel2=info['rel2']))
    assert len(data)==90
    save('session_processes.csv',data)
    out=[]
    for n in (5,10):
        for c in cases:
            q=[r for r in data if r['case']==c and r['group']==n]
            if not q:continue
            assert len(q)==6
            agg={k:st.mean(med([x[k] for x in q if x['node']==node]) for node in nodes) for k in
                 ('context','after_context_first','io','shared_proxy')}
            out.append(dict(case=c,group=n,**agg))
    save('session.csv',out)
def controls():
    data=[]
    for nd in nodes:
        with archive(nd,'controls') as z:
            for m in z:
                if not m.name.startswith('controls/') or not m.name.endswith('.log'):continue
                c,tag,rep=Path(m.name).stem.split('--')
                data.append(dict(node=nd,case=c,variant=tag,rep=rep,**attempt(load(z,m.name))))
    save_var('control_processes.csv',data)
    groups=defaultdict(list)
    for x in data:groups[(x['node'],x['case'],x['variant'])].append(x)
    summary=[]
    for (nd,c,tag),v in sorted(groups.items()):
        a=dict(node=nd,case=c,variant=tag,attempts=len(v),passed=sum(r['status']=='pass' for r in v))
        if a['passed']==a['attempts']:
            for k in columns:
                if all(k in r for r in v):a[k]=med(r[k] for r in v)
            a['route']=v[0]['route']
        summary.append(a)
    save_var('controls.csv',summary)
def reorder():
    slots={};trials=[]
    for nd in nodes:
        with archive(nd,'reorder') as z:
            for m in z:
                if not m.name.startswith('reorder/'):continue
                if m.name.endswith('.closure'):
                    for l in load(z,m.name).splitlines():
                        if not l.startswith('perm='):continue
                        a=kv(l);c,tag=Path(a['perm']).stem.split('--')
                        t=load(z,'reorder/'+c+'--'+tag+'.struct');v=kv(t)
                        slots[(c,tag)]=dict(case=c,policy=tag,directed=int(v['lu']),symmetric=int(a['symmetric']),
                          symmetric_over_directed=int(a['symmetric'])/int(v['lu']),products=int(v['useful']),
                          block_levels=int(v['levels']),symmetric_tree_height=int(a['levels']),
                          max_predecessors=int(a['max_lower']),cu10_fixed_slots='',cu10_fixed_status='')
                if m.name.endswith('.log'):
                    c,tag=Path(m.name).stem.split('--')
                    t=load(z,m.name);values=kv(t)
                    if tag=='fixed':
                        assert 'external_PQ=' in t
                        if 'library rc=0' in t:assert t.count('status=0 changed=0')==2
                    trials.append(dict(case=c,policy=tag,slots=values.get('factor_slots',''),**attempt(t)))
    for x in trials:
        if x['policy']=='fixed':
            slots[x['case'],'v10'].update(cu10_fixed_slots=x['slots'],cu10_fixed_status=x['status'])
    save_var('structure.csv',list(slots.values()))
    save_var('cudss_orders.csv',trials)
def posthoc():
    result=[];refs=[]
    for nd in nodes:
        with archive(nd,'rescue') as z:
            for m in z:
                if not m.name.startswith('rescue/'):continue
                if m.name.endswith('.quad'):
                    t=load(z,m.name)
                    r=dict(case=Path(m.name).stem,converged=int('accepted step=' in t))
                    if r['converged']:r.update(kv(t.splitlines()[-1]))
                    refs.append(r)
                if m.name.endswith('.log') and '--' in m.name:
                    c,tag,policy=Path(m.name).stem.split('--');t=load(z,m.name)
                    a=attempt(t);v=kv(t)
                    # The first plan and the retried plan may have different layouts.
                    if 'retry pivot=' in t:
                        for key in ('lu','useful','levels','prefix','swaps','bytes','tail'):
                            if key in v:a[key]=v[key]
                    r=dict(node=nd,case=c,experiment=tag,policy=policy,replanned=int('retry pivot=' in t),
                      rejected_at=v.get('pivot',''),first_wasted_ms=v.get('spent',''),replan_ms=v.get('elapsed',''),
                      alternate_rhs=int('rhs format=provided' in t),**a)
                    result.append(r)
    save_var('recovery.csv',result)
    if refs:save_var('rounded_static.csv',refs)
def klu():
    out=[]
    with archive('g0010','klucheck') as z:
        for m in z:
            if not m.name.startswith('klucheck/') or not m.name.endswith('.log') or '--' in m.name or '-' not in m.name:continue
            c,typ=Path(m.name).stem.rsplit('-',1);t=load(z,m.name)
            check=[kv(l) for l in t.splitlines() if l.startswith('Kcheck ')]
            trials=[kv(l) for l in t.splitlines() if l.startswith('Ktrial ') and int(kv(l)['it'])>=0]
            r=dict(case=c,rhs=typ,columns=sum(x['step']=='0' for x in check),direct=kv(t).get('direct',''),with_ir=kv(t).get('with_correction',''))
            if check:r['max_direct_rel2']=max(float(x['rel2']) for x in check if x['step']=='0')
            if len(trials)==7 and t.strip().endswith('KLU_PASS'):r['io']=med(float(q['ms']) for q in trials)
            out.append(r)
    save_var('klu_checks.csv',out)
if __name__=='__main__':
    variants();library_profile()
    aggregate(['g0010-traces.tgz','g0011-traces.tgz'],'profile')
    sessions();controls();reorder();posthoc();klu()
    print('Rebuilt all diagnostic tables.')
