"""Verify both nodes' independent control solves and each timing denominator.
Two host replicas of a parameter line do not count as two precision cases.
The stricter decision requires both independent controls, both output signals
and all three MAE definitions. Aborted tables are not counted as completed.
"""
from summarize import *
import re
SETS=[('hitH','H'),('certH','H'),('hitD','D'),('certD','D'),('runE','E'),('runF','F')]
SETS.extend(('stop'+s,s)for s in 'HDEF')
SETS.extend(('grid'+s,s)for s in 'HDEF')
SETS.append(('runG','G'))
SETS.extend(('guide'+s,s)for s in 'HD')
SETS.extend(('trace'+s,s)for s in 'EFG')
def load(z,k):return json.loads(z.extractfile(k).read())
def ok(x):
    test=max(float(x[k])for k in ('ref_mV','uniform_mV'))<1 and float(x['corr'])>.9
    assert int(x['pass_two'])==test
    assert int(x['pass_three'])==(test and float(x['integral_mV'])<1)
def at(x):return x['table'],x['method']
def scan():
    plan={r['table']:r for r in csv.DictReader((OUT/'holdout_plan.csv').open())}
    master=[];summary=[];alerts=[];proofs=[];totals=[];deltas=[]
    for tag,sec in SETS:
        names=[r for r in plan if plan[r]['section']==sec]
        base='hold'+sec
        control={};hist={};checks=collections.defaultdict(dict);rows={};miss={};label=None
        for host in HOSTS:
            guard=tag.startswith('stop')
            mesh=tag.startswith('grid')
            guide=tag.startswith('guide')
            trail=tag.startswith('trace')
            import contextlib
            with contextlib.ExitStack()as stack:
                key=('timeGrid'if sec in 'HD'else'timeGridMore')if mesh else('guard'if guard else tag)
                if guide:key='guideHD'
                if trail:key='traceEFG'
                z=stack.enter_context(read(host,key))
                ctl=stack.enter_context(read(host,dict(H='hitH',D='hitD',E='runE',F='runF',G='runG')[sec]))if guard or mesh or guide or trail else z
                info=load(z,tag+'/config.json')
                assert info['host']==host and info['section']==sec
                assert info['cores']==list(range(64,80)if mesh or guide else range(32,48))
                refinfo=load(ctl,base+'/config.json')
                assert refinfo['host']==host and refinfo['section']==sec
                if label:assert info['methods']==label
                label=info['methods']
                for name in names:
                    meta=load(ctl,base+'/'+name+'/input.json')
                    assert plan[name]['input_sha']==meta['input_sha']
                    for r in records(ctl,base+'/'+name+'/controls.csv'):
                        i=int(r['case'][1:]);k=r['mode']
                        if k in ('gear5','trap5'):assert r['status']=='0'
                        v=(r['status'],r['sha'])
                        assert control.setdefault((name,i,k),v)==v
                run=records(z,tag+'/runs.csv')
                raw={at(x):x for x in run}
                failures=records(z,tag+'/failures.csv')if tag+'/failures.csv'in z.getnames()else[]
                missing=set((n,m)for n in names for m in label)-raw.keys()
                assert missing==set(at(x)for x in failures)
                assert len(raw)==len(run)and not any(k in missing for k in raw)
                if host==HOSTS[0]:miss=missing
                assert miss==missing
                # Read summaries in archive order. A digest is over all 100
                # waveform hashes, with no rounding before the comparison.
                indexes={}
                for p in z.getmembers():
                    if not p.name.endswith('/summary.csv'):continue
                    path=p.name.split('/')
                    if len(path)!=4 or path[0]!=tag:continue
                    k=path[1],path[2]
                    if k not in raw:continue
                    items=records(z,p.name)
                    r=raw[k]
                    assert r['input_hash']==plan[k[0]]['input_sha']
                    assert [int(y['idx'])for y in items]==list(range(1,101))
                    assert digest(''.join(y['sha']for y in items).encode())==r['signature']
                    for key in ('points','retry','dc','tran','seeded','corrected','sent','accept','gpu','rollback','timeout','error','tested','reevaluated'):
                        if key in r:assert sum(int(u[key])for u in items)==int(r[key])
                    assert float(r['max_eta'])<=1.e-10 and int(r['timeout'])==0
                    assert int(r['sent'])==int(r['accept'])+int(r['rollback'])
                    indexes[k]=items
                    if k[1].startswith('gpu'):
                        assert raw[k[0],k[1][3:]]['signature']==r['signature']
                    assert hist.setdefault(k,r['signature'])==r['signature']
                    for i,x in enumerate(items,1):
                        assert rows.setdefault(k+(i,),x['sha'])==x['sha']
                        if int(x['error']):
                            assert int(x['error'])<=int(x['rollback'])and x.get('reject_codes')
                            assert all(0<int(c)<16 for c in x['reject_codes'].split())
                            proofs.append(dict(section=sec,series=tag,host=host,table=k[0],method=k[1],**x))
                assert indexes.keys()==raw.keys()
                repo,prefix=('run'+sec,'recount'+sec+'/')if sec in ('F','G')else('jointOne','recountA/')
                if guard:repo,prefix='guard','recountStop/'
                if trail:repo,prefix='traceEFG','recountTrace/'
                if mesh or guide:
                    assert all(r['sent']=='0'and r['gpu']=='0' for r in run)
                    counters={at(r):dict(**r,complete='1',wasted_sent='0')for r in run}
                else:
                    audit=stack.enter_context(read(host,repo))
                    counters={(a['run'],a['idx']):a for a in records(audit,prefix+tag+'.csv')}
                    assert counters.keys()==set(raw)|missing
                    if guard:assert not any(int(x['sent'])for x in counters.values())
                    for row in ([]if guard else records(audit,prefix+tag+'.checks.csv')):
                        assert row['from_client']==row['from_card'] and row['gpu']==row['committed']
                        assert row['rejected']==row['rollback'] and row['device_bytes']==row['client_bytes']
                        assert int(row['timeouts'])==0
                for r in run:
                    detail=tag+'/'+r['table']+'/'+r['method']+'/'
                    time,=records(z,detail+'timing.csv')
                    assert time['full_ms']==r['full_ms'] and int(time['points'])==int(r['points'])
                    c=counters[at(r)]
                    assert c['complete']=='1'
                    for field in ('sent','accept','exec','rollback','error','tr_gpu','tr_sent','bytes'):
                        if field in r and not int(c['wasted_sent']):assert r[field]==c[field],(field,r,c)
                    item=dict(series=tag,section=sec,host=host,first_core=info['cores'][0],**r)
                    item.update(prior_gpu_field=r['gpu'],gpu=c['gpu'],wasted_sent=c['wasted_sent'])
                    master.append(item)
                for x in records(z,tag+'/scores.csv'):
                    key=at(x)+(int(x['idx']),)
                    ref=x['reference'];v=(x['table'],key[-1],ref)
                    assert control[v]==('0',x['reference_sha']) and rows[key]==x['sha']
                    ok(x)
                    if ref in checks[key]:assert checks[key][ref]==x
                    checks[key][ref]=x
                if tag=='runE':
                    with read(host,'hitEfirst')as initial:
                        for r in records(initial,'hitE/runs.csv'):assert hist[at(r)]==r['signature']
                        src='gpuseedc1t2'if host=='g0010'else'gpux2'
                        a='hitE/E11/'+src+'/'
                        for i in range(1,101):
                            assert digest(initial.extractfile(a+f'test_{i:03d}_tran.out').read())==rows['E11',src,i]
        assert set(rows)==set(checks)
        for n in names:
            for i in range(1,101):
                assert all((n,i,k)in control for k in ('gear5','trap5','lte1','lte2'))
        for k,arm in label.items():
            q=[r for r in master if r['series']==tag and r['method']==k]
            matching=[]
            cfg=dict(section=sec,series=tag,method=k)
            for (name,m,i),values in checks.items():
                if m!=k:continue
                probe='lte'+k[-1]
                assert 'gear5'in values and 'trap5'in values
                assert (control[name,i,probe][0]=='0')==(probe in values)
                f=[values[s]for s in ('gear5','trap5')]
                result=dict(**cfg,table=name,idx=i,sha=f[0]['sha'],
                    fine_two=min(int(x['pass_two'])for x in f),
                    fine_all=min(int(x['pass_three'])for x in f),
                    max_ref_mV=maxv(f,'ref_mV'),max_uniform_mV=maxv(f,'uniform_mV'),
                    max_integral_mV=maxv(f,'integral_mV'),max_peak_mV=maxv(f,'peak_mV'),
                    min_corr=min(nums(f,'corr')),peer_ok=int(probe in values),
                    peer_pass=int(values[probe]['pass_two'])if probe in values else '',
                    peer_identical=int(values[probe]['identical'])if probe in values else '')
                matching.append(result)
                if not result['fine_all'] or not result['peer_pass']:alerts.append(result)
            n=len(matching)
            assert n*2==len(q)*100
            for r in q:
                assert r['signature']==hist[at(r)]
            def nr(p):return int(sum(nums(matching,p)))
            t=dict(**cfg,arm=arm,requested=len(names)*100,completed=n,
                failed_tables=' '.join(sorted(v for v,m in miss if m==k)),
                fine_two=nr('fine_two'),fine_all=nr('fine_all'),
                peer_available=nr('peer_ok'),peer_pass=nr('peer_pass'),peer_identical=nr('peer_identical'),
                max_integral_mV=maxv(matching,'max_integral_mV'),max_peak_mV=maxv(matching,'max_peak_mV'),
                **{s:med(q,s)for s in ('recorded','consulted','hints','limited','relaxed','waitguide','exhausted')},
                worst_two_mV=max(maxv(matching,'max_ref_mV'),maxv(matching,'max_uniform_mV')),
                min_corr=min(nums(matching,'min_corr')))
            summary.append(dict(**t,**{s:med(q,s)for s in ('full_ms','outer_ms','dc','tran','gpu','retry','seeded','reevaluated','abandoned','ceiling','waitbridge','points','rejected_steps','promoted','restrained','stopped_mesh')}))
        # Compare only completed tables and announce any excluded workload.
        local=[r for r in master if r['series']==tag]
        for m in label:
            alternatives=['base'+m[-1]]
            if m.startswith('xg'):alternatives.append('x2')
            if m.startswith('seedg'):alternatives.append('seedc1t2')
            if m.startswith('xm'):alternatives.append('xg2t2')
            if m.startswith('seedm'):alternatives.append('seedg2t2')
            if m.startswith('seedu'):alternatives+=['seedm5t2','seedu8t2','seedu9t2']
            if m.startswith('gpu'):alternatives+=[m[3:]]
            if m.startswith(('seedc','woodc')):alternatives+=[m.split('c')[0]+m[-1]]
            for a in alternatives:
                if m==a or a not in label:continue
                both=[n for n in names if (n,m)in hist and (n,a)in hist]
                q=[r for r in local if r['table']in both]
                if len(both)>1:deltas.append(dict(section=sec,series=tag,shared_tables=len(both),**paired(q,m,a,'full_ms','table','method')))
    by={(r['host'],r['series'],r['table'],r['method']):r for r in master}
    for (host,tag,case,m),r in by.items():
        if tag.startswith(('trace','guide')) and m in ('seedu8t2','seedu9t2','seedm5t2'):
            assert r['signature']==by[host,tag,case,'seedm5t2']['signature']
            if tag.startswith('trace'):
                peer='runG' if tag[-1]=='G' else 'grid'+tag[-1]
                assert r['signature']==by[host,peer,case,'seedm5t2']['signature']
    write('holdout',summary);write('holdout_runs',master);write('holdout_differences',alerts)
    write('holdout_rejections',proofs);write('holdout_effects',deltas)
if __name__=='__main__':scan()
