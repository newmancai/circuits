"""Follow-up and baseline audit. Preserve the original, independent V10 scorecard."""
from adaptive import *
follow=rows('external/inventory.csv')
newcases=[r['case'] for r in follow]
cases60=cases+newcases
cohort60={r['case']:r['cohort'] for r in source+follow}
assert len(cases60)==len(cohort60)==60
def load_logs(stage,preview=False):
    isval=stage=='verify60'
    data=[];sigs=set();sass=set()
    for node in nodes:
        with archive(node,'prestudy' if preview else stage) as z:
            if isval:
                assert 'H200' in load(z,'verify60/platform.txt')
                src=extract(z,'sealed/input.sha256')
                sigs.add(digest(src))
                sass.add(load(z,'sealed/sass.sha256').split()[0])
                with tarfile.open(fileobj=io.BytesIO(extract(z,'sealed/src.tgz'))) as ss:
                    for line in src.decode().splitlines():
                        check,k=line.split()
                        assert digest(extract(ss,k))==check==digest(Path(k).read_bytes()),k
            else:
                with tarfile.open(fileobj=io.BytesIO(extract(z,'rivals/src.tgz'))) as ss:
                    for k in ('challenge/sweep.py','challenge/setup.py','challenge/run.sh','klu.cpp'):
                        assert extract(ss,k)==Path(k).read_bytes(),k
            if not preview:
                assert 'FINISHED' in load(z,stage+'.out')
                if isval:assert 'FINISHED 648' in load(z,'verifycpu.out')
            for raw in load(z,stage+('/records.jsonl' if isval else '/manifest.jsonl')).splitlines():
                r=json.loads(raw)
                name=r.get('log',r.get('file'))
                if preview and (r.get('phase','static')!='static' or name not in z.getnames()):continue
                c,method,ix=r['case'],r['method'],r['rep']
                assert r['host']==node and c in cohort60
                if isval:assert r['cohort']==cohort60[c] and str(r['card'])=='2'
                blob=extract(z,name)
                assert digest(blob)==r['sha256'],name
                t=blob.decode('utf8','replace')
                phase=r.get('phase','static')
                q=info(t) if method!='kluir' else {'status':'timeout' if r['rc']==124 else 'failed'}
                if r['rc']==0:
                    assert q['status']=='pass' and q['trials']==7,name
                    if method in ('btf','colamd','cu10'):assert q['graph']==0,name
                    if method in ('cu10g','amd','multi','general'):assert q['graph']==1,name
                    if phase=='physical':assert 'rhs format=provided column='+str(ix)+' ' in t
                    if phase in ('perturb','scaled'):assert 'seq='+phase in t
                    if method.startswith('ck') and method.endswith('f'):
                        assert 'PASS cpu=fused' in t
                        q.pop('rf');q.pop('tri')
                else:
                    assert q['status']!='pass',name
                    if r['rc']==124:q['status']='timeout'
                data.append(dict(node=node,cohort=cohort60[c],case=c,method=method,rep=ix,phase=phase,
                                 log=name,sha256=r['sha256'],rc=r['rc'],start=r['start'],elapsed=r['elapsed'],
                                 cores=r.get('cores',''),**q))
    assert not isval or len(sigs)==len(sass)==1
    print(stage,len(data),'entries',sigs,sass)
    index=Counter((x['node'],x['case'],x['phase'],x['method'],x['rep']) for x in data)
    assert max(index.values())==1
    if not preview:
        required=set()
        for n in nodes:
            for c in cases60 if isval else cases:
                if isval:
                    opts=['v10','plus','cu10g']+(['cu10','multi','amd'] if c in newcases else [])
                    for ph,m in product(('perturb','scaled'),['plus','cu10g','v10'] if c in newcases else ['plus']):
                        required.add((n,c,ph,m,0))
                    if c in newcases:
                        for m in ('ck8','ck48'):required.add((n,c,'cpu',m,0))
                else:
                    opts='amd multi general btf colamd ck8f ck48f'.split()
                    if c in targets:opts.append('ck1f')
                    if c=='twotone':opts.append('kluir')
                for m,i in product(opts,range(3 if c in targets else 1)):required.add((n,c,'static',m,i))
            if isval:
                with archive(n,'formal') as f:
                    for s in load(f,'formal/rhs.tsv').splitlines():
                        _,c,count,_=s.split('\t')
                        for m,i in product(('v10','plus','cu10g'),range(int(count))):
                            required.add((n,c,'physical',m,i))
        assert required==set(index),list(required^set(index))[:4]
    return data
def ordered_cpu():
    rec=[]
    for n in nodes:
        with archive(n,'cpupilot') as z:
            for a in z:
                if not a.name.startswith('cpupilot/') or '--ck' not in a.name or not a.name.endswith('.log'):continue
                c,policy,threads=Path(a.name).stem.split('--')
                assert c in cases[5:10] and threads=='16'
                rec.append(dict(node=n,case=c,method='ck16_'+policy[2:],**info(load(z,a.name))))
    assert len(rec)==50
    return rec
def usable(r):return str(r.get('valid'))=='1'
def combine(rivals,extend,ck):
    first=[r for r in rows('methods.csv') if r['phase'] in ('static','ir_static')]
    extra=[r for r in extend if r['phase'] in ('static','cpu')]
    paired={(r['case'],r['method']):r for r in extra}
    # Use primary static runs on card 6 for the first 40 and the new ones
    # on card 2 for the final 20. Do not cherry-pick across card repeats.
    mix=first+rivals+[r for r in extra if r['case'] in newcases]
    # Do not select CPU settings from probes that could overlap other jobs.
    # Use only the separate sweep over thread counts and both CPU APIs.
    mix=[r for r in mix if not r['method'].startswith('ck')]
    mix.extend(rows('isolated.csv'))
    gpu_names='cu10 cu10g cu08 cu08g cu10gir cu08gir amd multi general btf colamd'.split()
    expanded=[]
    for c in cases60:
        h=dict(case=c,cohort=cohort60[c],document=targets.get(c,''))
        for field,m in [('same_v10','v10'),('plus','plus'),('same_cu','cu10g')]:
            r=paired.get((c,m))
            if r:
                h[field+'_status']='pass' if usable(r) else 'failed'
                for k in ['io','resident','first','proxy','lu','levels','useful','component','rel2','eta']:
                    h[field+'_'+k]=r.get(k,'')
        for field,ms in [('v10',['v10']),('gpu',gpu_names),('cpu',[r['method'] for r in mix if r['method'].startswith('ck')])]:
            pool=[r for r in mix if r['case']==c and r['method'] in ms]
            h[field+'_tested']=len(pool)
            for measure in ('io','proxy'):
                vals=[(float(r[measure]),r['method']) for r in pool if usable(r)]
                if vals:
                    v,m=min(vals)
                    h[field+'_'+measure]=v
                    h[field+'_'+measure+'_method']=m
        for base,alg,k in product(['cpu','gpu','same_cu'],['plus','v10','same_v10'],['io','proxy']):
            if h.get(base+'_'+k) and h.get(alg+'_'+k):
                h[base+'_over_'+alg+'_'+k]=float(h[base+'_'+k])/float(h[alg+'_'+k])
        expanded.append(h)
    return expanded
def coverage60(data):
    coverage=[]
    for group in ['all','initial40','original','large5','small5','development','heldout','followup']:
        sel=[r for r in data if group=='all' or group==r['cohort'] or (group=='initial40' and r['case'] in cases) or
             (group=='large5' and r['case'] in cases[:5]) or (group=='small5' and r['case'] in cases[5:10])]
        for a,b in [('same_v10','plus'),('same_cu','plus'),('same_cu','same_v10'),('gpu','plus'),('gpu','v10'),('cpu','plus'),('cpu','v10')]:
            for k in ('io','proxy'):
                vals=[float(r[a+'_'+k])/float(r[b+'_'+k]) for r in sel if r.get(a+'_'+k) and r.get(b+'_'+k)]
                coverage.append(dict(group=group,baseline=a,solver=b,metric=k,count=len(sel),
                        baseline_pass=sum(bool(r.get(a+'_'+k)) for r in sel),solver_pass=sum(bool(r.get(b+'_'+k)) for r in sel),
                        paired=len(vals),wins=sum(v>1 for v in vals),geomean=st.geometric_mean(vals) if vals else ''))
    return coverage
def extended(preview=False):
    rivals=load_logs('rivals',preview)
    checks=load_logs('verify60',preview)
    aux=ordered_cpu()
    more=aggregate_rows(rivals,['cohort','case','method'])
    new=aggregate_rows([r for r in checks if r['phase']!='physical'],['cohort','case','phase','method'])
    ck=aggregate_rows(aux,['case','method'])
    rhs=aggregate_rows([r for r in checks if r['phase']=='physical'],['case','rep','method'])
    expanded=combine(more,new,ck)
    cover=coverage60(expanded)
    if not preview:
        for stem,d in [('rival_processes',rivals),('rival_methods',more),('ck_ordered',ck),('ck_ordered_processes',aux),
                       ('verify_processes',checks),('extended_methods',new),('verified_rhs',rhs),('expanded',expanded),
                       ('expanded_coverage',cover),('extra_failures',[x for x in rivals+checks+aux if x['status']!='pass'])]:
            save_var(stem+'.csv',d)
    for r in cover:
        if r['metric']=='io' and r['solver']=='plus' and r['group'] in ('all','original','followup'):
            print(*[r[k] for k in ('group','baseline','solver','baseline_pass','solver_pass','paired','wins','geomean')])
    return expanded,checks,more,new
if __name__=='__main__':extended('--preview' in sys.argv)
