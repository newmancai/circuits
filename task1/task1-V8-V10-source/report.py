"""Recompute tables from the original logs. Python 3.9+, standard library."""
from metrics import *
import json,io
from collections import defaultdict,Counter
from itertools import product
columns='first io resident proxy rf tri analyze factor plan init match ordering symbolic cost scale factor_forward back check capture lu useful levels nodes blocks stored rect implicit targets scalar blocked padded bytes swaps prefix eliminated residual candidate corrections calls above_target eta rel2 component'.split()
source=rows('inventory.csv')
cases=[r['case'] for r in source]
cohort={r['case']:r['cohort'] for r in source}
targets={r['matrix']:round(float(r['team_weighted_ms_est']),3) for r in rows('targets.csv')}
allmethods='v7 v8 v9 v10 vopen cu08 cu10 cu08g cu10g ck1 ck8 ck48'.split()
def archive(machine,tag):
    return tarfile.open(machine+'-'+tag+'.tgz')
def digest(b):return hashlib.sha256(b).hexdigest()
def extract(z,n):return z.extractfile(n).read()
def get_data(tag,strict):
    processes=[];digests=set();builds=[];pairs=[]
    for node in nodes:
        with archive(node,tag) as z:
            sha=extract(z,'formal/source.sha256')
            digests.add(digest(sha))
            with tarfile.open(fileobj=io.BytesIO(extract(z,'formal/src.tgz'))) as ss:
                for line in sha.decode().splitlines():
                    expected,name=line.split()
                    assert digest(extract(ss,name))==expected,name
                    assert digest(Path(name).read_bytes())==expected,'changed source '+name
            assert 'NVIDIA H200' in load(z,'formal/platform.txt')
            builds.append({Path(s.split()[1]).name:s.split()[0] for s in load(z,'formal/binaries.sha256').splitlines()})
            for raw in load(z,'formal/manifest.jsonl').splitlines():
                r=json.loads(raw)
                assert r['host']==node and r['case'] in cases
                data=extract(z,r['log']);assert digest(data)==r['sha256']
                t=data.decode('utf8','replace')
                h=dict(node=node,cohort=cohort[r['case']],case=r['case'],phase=r['phase'],method=r['method'],rep=r['rep'],
                       sequence=r['seq'],rc=r['rc'],log=r['log'],start_utc=r['start_unix'],wall_s=r['wall_s'],affinity=r['affinity'])
                if r['method']=='pairs':
                    checks=[kv(l) for l in t.splitlines() if l.startswith('pair ')]
                    for q in checks:pairs.append(dict(node=node,case=r['case'],**q))
                    if r['rc']==0:
                        assert t.strip().endswith('PAIRS count='+str(len(checks)))
                        assert all(float(x['eta'])<=1.e-10 for x in checks)
                elif r['rc']==0:
                    q=parse(t)
                    assert q['trials']==7 and t.splitlines()[0].startswith('matrix=')
                    if r['phase'].endswith('physical'):
                        assert 'rhs format=provided column='+str(r['rep'])+' ' in t
                    if r['method'].startswith('cu'):
                        assert q['graph']==int('g' in r['method'])
                    if r['phase'].endswith('stress'):
                        assert 'seq='+r['seq'] in t
                    h.update(q)
                if r['rc']!=0:
                    h['failure']=' | '.join(t.splitlines()[-3:])[-360:]
                processes.append(h)
    assert len(digests)==1,'the nodes did not use the same code'
    for k in builds[0]:
        if builds[0][k]!=builds[1][k]:print('Different binary digest',k)
    index=Counter((r['node'],r['phase'],r['case'],r['method'],r['rep'],r['sequence']) for r in processes)
    assert max(index.values())==1,'duplicate attempt'
    if strict:
        for node,c in product(nodes,cases):
            orig=cohort[c]=='original'
            for m in allmethods:
                count=(1 if m=='ck1' else 3) if orig else int(m not in {'v8','v9','ck1','cu08g'})
                for i in range(count):
                    assert index[node,'static',c,m,i,'static']==1,(node,c,m,i)
            for m,s in product(('v10','cu10g'),('perturb','scaled')):
                assert index[node,'stress',c,m,0,s]==1,(node,c,m,s)
        for node in nodes:
            with archive(node,tag) as z:
                rhs=[l.split('\t') for l in load(z,'formal/rhs.tsv').splitlines()]
                assert len(rhs)==18 and sum(int(x[2]) for x in rhs)==36
                for _,c,n,_ in rhs:
                    assert index[node,'physical',c,'pairs',0,'static']==1
                    if any(r['node']==node and r['case']==c and r['method']=='pairs' and r['rc'] for r in processes):continue
                    for j,m in product(range(int(n)),('v10','cu10g')):
                        assert index[node,'physical',c,m,j,'static']==1,(node,c,j,m)
    print('Verified',len(processes),'process logs. Source manifest',next(iter(digests)))
    return processes,pairs
def summary(v,node=None):
    if not v:return {}
    first=v[0]
    h={k:first[k] for k in ('cohort','case','phase','method','sequence')}
    if node:h['node']=node
    good=[r for r in v if not r['rc']]
    h.update(attempts=len(v),passed=len(good))
    # No survivor-only times, even if only one repetition failed.
    machines=sorted({r['node'] for r in v})
    h['valid']=int(len(good)==len(v) and (node is not None or len(machines)==2))
    if not h['valid']:return h
    for k in columns:
        if not all(k in x for x in v):continue
        if k in ('rel2','eta','component'):value=max(x[k] for x in v)
        elif k in ('calls','above_target','corrections'):value=sum(x[k] for x in v)
        else:value=st.mean(med([x[k] for x in v if x['node']==m]) for m in machines)
        h[k]=value
    for k in ('io','proxy','first'):
        h[k+'_min']=min(x[k] for x in v);h[k+'_max']=max(x[k] for x in v)
    h['route']='/'.join(sorted({x.get('route','') for x in v}))
    return h
def summarize(data,prefix=''):
    save_var(prefix+'processes.csv',data)
    failures=[r for r in data if r['rc']]
    save_var(prefix+'failures.csv',failures or [dict(status='no failures')])
    summaries=[];pernode=[];groups=defaultdict(list)
    for r in data:
        if r['method']!='pairs':groups[(r['phase'],r['case'],r['method'],r['sequence'])].append(r)
    for k,v in groups.items():
        summaries.append(summary(v))
        for node in nodes:
            sel=[x for x in v if x['node']==node]
            if sel: pernode.append(summary(sel,node))
    save_var(prefix+'per_node.csv',pernode)
    save_var(prefix+'methods.csv',summaries)
    ds=[r for r in summaries if r['phase']=='static']
    table={(r['case'],r['method']):r for r in ds}
    scorecard=[];break_even=[];paired=[]
    for c in cases:
        if not any((c,m) in table for m in allmethods):continue
        t=targets.get(c)
        row=dict(cohort=cohort[c],case=c,target_ms=t if t is not None else '')
        for m in allmethods:
            a=table.get((c,m),{})
            row[m+'_status']='pass' if a.get('valid') else 'failed' if a else 'untested'
            for k in ('io','proxy','first','resident'):
                if k=='resident' and m.startswith('ck'):continue
                row[m+'_'+k]=a.get(k,'')
        for label,ms in [('cpu',['ck1','ck8','ck48']),('gpu',['cu08','cu10','cu08g','cu10g'])]:
            for k in ['io','proxy']:
                opts=[(row[m+'_'+k],m) for m in ms if row[m+'_status']=='pass']
                if opts:
                    best,algo=min(opts)
                    row[label+'_best_'+k]=best;row[label+'_which_'+k]=algo
                    if row['v10_status']=='pass':
                        row[label+'_over_v10_'+k]=best/row['v10_'+k]
        if row['v10_status']=='pass':
            if t:row['document_over_v10']=t/row['v10_proxy']
            if row['v7_status']=='pass':row['v7_over_v10_io']=row['v7_io']/row['v10_io']
            for m in ['ck1','ck8','ck48','cu08','cu10','cu10g']:
                if row[m+'_status']!='pass':continue
                gap=row['v10_first']-row[m+'_first']
                win=row[m+'_io']-row['v10_io']
                if win<=0:threshold=1 if win==0 and gap<=0 else 'never_long_run'
                else:threshold=1+max(0,math.ceil(gap/win))
                break_even.append(dict(case=c,against=m,first_extra_ms=gap,saving_per_additional_ms=win,
                         smallest_n_no_slower_thereafter=threshold))
        scorecard.append(row)
    save_var(prefix+'summary.csv',scorecard)
    if break_even:save_var(prefix+'crossover.csv',break_even)
    coverage=[]
    for subset in ['all','original','large5','development','heldout']:
        def subsetok(c):
            return subset=='all' or cohort[c]==subset or (subset=='large5' and c in cases[:5])
        for m in allmethods[1:]+['v7','best_gpu','best_cpu']:
            q=[x for x in scorecard if subsetok(x['case'])]
            status=[(x,x.get(m+'_io') if not m.startswith('best_') else x.get(m[5:]+'_best_io')) for x in q]
            tested=sum(x.get(m+'_status','')!='untested' for x in q) if not m.startswith('best_') else len(q)
            ok=[(x,y) for x,y in status if y]
            times=[y/x['v10_io'] for x,y in ok if x['v10_status']=='pass']
            coverage.append(dict(group=subset,method=m,tested=tested,passed=len(ok),paired=len(times),
                                 v10_io_wins=sum(v>1 for v in times),geomean_method_over_v10=st.geometric_mean(times) if times else ''))
    save(prefix+'coverage.csv',coverage)
    for phase in ('physical','stress'):
        sel=[x for x in summaries if x['phase']==phase]
        if sel:save_var(prefix+phase+'.csv',sel)
    print('Failures by phase/method:',Counter((x['phase'],x['method']) for x in failures))
    return scorecard,summaries
if __name__=='__main__':
    prod=len(sys.argv)<2
    tag='formal' if prod else sys.argv[1]
    pre='' if prod else tag+'_'
    data,pairs=get_data(tag,prod)
    tab,summary_rows=summarize(data,pre)
    if pairs:save_var(pre+'paired_reference.csv',pairs)
    for q in tab:
        print(q['case'],*[round(q[k],4) if q.get(k) else '-' for k in ('v10_io','v10_proxy','vopen_io','cu10_io','ck48_io','target_ms')])
