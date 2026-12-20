"""Verify numerical invariance independently of scheduler order, then summarize.
Every E/G job, including warmup, is compared with the matching row at solo CPU.
The old bounded waiting trial is retained as a negative control.
"""
from summarize import *
SETS=[
 ('jointOne','recountA',['pureWarm','pureCold']),
 ('jointMore','recountB',['manyWarm'+k for k in '1248']),
 ('jointStream','recountC',['sweep'+s+k for s in ['Warm','Cold']for k in '12']),
 ('jointAbl','recountE',['abWarm1','abWarm2']),
 ('jointLinks','recountLinks',['linkWarm1','linkWarm2','shadowWarmP','shadowWarmE']),
 ('jointWake','recountWake',['notifyWarmP','notifyWarm1','notifyWarm2']),
 ('gateOne','recountGate',['gateWarm','gateCold']),
 ('gateQueue','recountGW',['gateWarm1','gateWarm2']),
 ('gateMulti','recountMulti',['gateManyWarm'+k for k in '1248']+['gateCold1','gateCold2']),
 ('meshOne','recountMesh',['meshWarm','meshCold']),
 ('trailOne','recountTrail',['trailWarm']),
 ('trailQueue','recountPath',['trail'+s+k for s in ['Warm','Cold']for k in '12']),
 ('meshRelay','recountRelay',['wake1Warm1','wake2Warm1','wake4Warm1','wake1Warm2']),
 ('meshQueue','recountMix',['mesh'+s+k for s in ['Warm','Cold']for k in '12']),
 ('jointFix','recountD',['fix'+s+k for s in ['Warm','Cold']for k in '12'])]
def load(z,path):return json.load(z.extractfile(path))
def public():
    with read(HOSTS[0],'jointGrade')as z:
        ref={r['model']:r['signature']for r in records(z,'pureWarm/graded/index.csv')}
    with read(HOSTS[0],'gateGrade')as z:
        for r in records(z,'gateWarm/graded/index.csv'):
            assert ref.setdefault(r['model'],r['signature'])==r['signature']
    with read(HOSTS[0],'runE')as z:
        eq={'x2':'vector2','seedc1t2':'checked2','woodc1t2':'checkedwood2'}
        e={(r['input_hash'],eq[r['method']]):r['signature']for r in records(z,'runE/runs.csv')if r['method']in eq}
    with read(HOSTS[0],'guard')as z:
        eq={'xg2t2':'guarded2','seedg2t2':'guardchecked2','x2':'vector2','seedc1t2':'checked2'}
        for r in records(z,'stopE/runs.csv'):
            if r['method']in eq:assert e.setdefault((r['input_hash'],eq[r['method']]),r['signature'])==r['signature']
    with read(HOSTS[0],'meshGrade')as z:
        for r in records(z,'meshWarm/graded/index.csv'):
            assert ref.setdefault(r['model'],r['signature'])==r['signature']
    with read(HOSTS[0],'runG')as z:
        eq={'xm5t2':'mesh2','seedm5t2':'meshchecked2','xg2t2':'guarded2'}
        for r in records(z,'runG/runs.csv'):
            if r['method']in eq:assert e.setdefault((r['input_hash'],eq[r['method']]),r['signature'])==r['signature']
    with read(HOSTS[0],'trailGrade')as z:
        for r in records(z,'trailWarm/graded/index.csv'):
            assert ref.setdefault(r['model'],r['signature'])==r['signature']
    # The public checker runs once per distinct waveform. The controls
    # must match that same reference on every run, including warmup.
    for alias in ('pathchecked9t2','pathchecked8t2'):ref[alias]=ref['meshchecked2']
    ref['pathchecked7t2']=ref['pathchecked3t2']
    with read(HOSTS[0],'traceEFG')as z:
        eq={'seedu1t2':'pathchecked1t2','seedu2t2':'pathchecked2t2','seedm5t2':'meshchecked2'}
        for r in records(z,'traceG/runs.csv'):
            if r['method']in eq:assert e.setdefault((r['input_hash'],eq[r['method']]),r['signature'])==r['signature']
    return ref,e
def check_service(z,name,tag,host):
    out=[];d=name+'/'+tag
    clients=records(z,d+'.csv')
    for x in records(z,d+'.checks.csv'):
        q=[c for c in clients if c['service']==x['service']]
        for a,b,c in [('from_card','from_client','sent'),('committed','gpu','gpu'),
                  ('rejected','rollback','rollback'),('device_bytes','client_bytes','bytes')]:
            assert int(x[a])==int(x[b])==sumv(q,c),(name,tag,x,a)
        assert int(x['timeouts'])==sumv(q,'timeout')==0
        assert int(x['discarded'])==sumv(q,'wasted_sent')
        out.append(dict(host=host,**x))
    assert sumv(clients,'gpu')==sumv(out,'committed')
    return out,{(r['run'],r['idx']):r for r in clients}
def check_run(z,host,tag,code,c,stats,ref,other):
    raw=records(z,tag+'/runs.csv')
    cfg=load(z,tag+'/config.json')
    assert cfg['host']==host and cfg['cpus']==list(range(32,48))
    data=records(z,tag+'/inputs.csv')
    calls=len(data);keys=cfg['policies'];life=cfg['lifecycle']
    assert len(raw)==(int(cfg['reps'])+int(life=='warm'))*len(keys)
    assert len(c)==len(raw)*calls
    requests=group(records(z,tag+'/proof.csv'),'run')
    assert len(requests)==len(raw)
    order=[k for v in cfg['order']for k in v]
    assert [r['key']for r in raw]==order
    run=[];allq=[]
    common=dict(host=host,series=tag,trial_group=code,cards=int(cfg['cards']),pattern=cfg['pattern'],lifecycle=life,relays=int(cfg.get('relays',0)))
    for r in raw:
        h=r['folder'];key=r['key'];model=r['math']
        assert [model,r['mode']]==keys[key] and not r['error']
        assert float(r['max_eta'])<=1.e-10
        assert int(r['timeout'])==0 and not int(r['retries'])
        q=requests[h,];req=records(z,tag+'/'+h+'/requests.csv')
        assert len(q)==calls==len(req)==int(r['n'])
        assert digest(''.join(a['signature']for a in q).encode())==r['signature']
        assert sumv(req,'gpu_available')==int(r['device_batches'])
        assert abs(float(r['last_exit_ms'])-maxv(req,'exit_ms'))<1.e-5
        for m in 'sent accept exec tr_gpu tr_sent bytes dc tran rollback seeded tested reevaluated corrected'.split():
            assert sumv(q,m)==int(r[m])
        assert sumv(q,'error')==int(r['arithmetic_reject'])
        bad=0;gcount=0
        for a,b,t in zip(q,req,data):
            assert a['table']==b['idx']==t['seq']and b['root']==t['src']
            assert a['key']==key and a['rep']==r['rep']and a['points']==b['points']
            assert b['at_ms']==t['arrival']and float(b['start_ms'])>=float(b['at_ms'])
            assert sum(int(a[k])for k in ('accept','rollback'))==int(a['sent'])
            expected=ref[model]if t['src']=='publicsrc/task2'else other[t['input_sha'],model]
            match=int(a['signature']==expected)
            bad+=1-match
            v=c[h,a['table']]
            assert not int(v['wasted_sent'])
            for field in ('sent','accept','tr_gpu','tr_sent','bytes','rollback','exec','timeout','error'):
                assert a[field]==v[field]
            if code not in ('jointOne','jointMore'):assert a['gpu']==v['gpu']
            gcount+=int(v['gpu'])
            item=dict(**common,**a,match=match,prior_gpu_field=a['gpu'],expected=expected,input_sha=t['input_sha'])
            item.update(gpu=v['gpu'],**b)
            allq.append(item)
        if tag.startswith('shadow'):
            assert sumv(q,'proof')==int(r['accept'])>0 and not gcount
        if 'same_row'in r:
            for k in 'same_row rotated meta_bytes less_in less_out reuse_y waitbridge donor'.split():
                assert int(r[k])==sumv(q,k)
        row=dict(**common,invalid_tables=bad,prior_gpu_field=r['gpu'],**r)
        row['gpu']=gcount
        row['gpu_dc']=gcount-int(row['tr_gpu'])
        assert row['gpu_dc']>=0
        run.append(row)
        assert not bad or code=='jointStream',(common,r,bad)
    return run,allq
def verify_dependencies(jobs):
    failures=[];detail=[]
    for host in HOSTS:
        index={(a['series'],a['run'],a['root'].split('/')[-2]):a for a in jobs if a['host']==host and a['pattern']=='surges'}
        with read(host,'jointAbl')as z:
            bad=records(z,'auditOld/bad.csv')
            for row in bad:
                assert row['expected_seed']=='1' and row['got']=='0'
                assert int(row['wait_ns'])>=200000000 and row['sha']!=row['ref']
            first=bad[0];method='x2'if first['key'].startswith('x2-')else'seedc1t2'
            old='auditOld/'+first['label']+'/'+first['run']+'/b%04d/'%(int(first['table'][1:])-1)
            ref='auditOld/runE/'+first['table']+'/'+method+'/'
            file='test_%03d_tran.out'%int(first['idx'])
            assert digest(z.extractfile(old+file).read())==first['sha']
            assert digest(z.extractfile(ref+file).read())==first['ref']
            failures.extend(dict(host=host,**x)for x in bad)
            for s in ['auditOld','auditFix','auditAbl']:
                rows=records(z,s+'/tables.csv')
                assert len(rows)==(1344 if s=='auditAbl'else 2304)
                assert sumv(rows,'changed')==sumv(rows,'missed')==(len(bad)if s=='auditOld'else 0)
                for x in rows:
                    r=index[x['label'],x['run'],x['table']]
                    assert all(r[k]==x[k]for k in ['key','expected','rep','seeded','signature'])
                    assert int(x['unexplained'])==0 and int(x['missed'])==99-int(x['seeded'])
                    assert int(x['changed'])==int(x['missed'])and bool(r['match'])==bool(int(x['changed'])==0)
                    detail.append(dict(host=host,phase=s,**x))
    write('dependency_misses',failures);write('dependency_checks',detail)
def results():
    ref,other=public()
    data=[];jobs=[];audits=[];checks=[];deltas=[];negative=[]
    for h in HOSTS:
        for code,name,tags in SETS:
            with read(h,code)as z:
                for tag in tags:
                    service,c=check_service(z,name,tag,h);checks.extend(service)
                    r,t=check_run(z,h,tag,code,c,service,ref,other)
                    data.extend(r);jobs.extend(t)
    keep=[r for r in subset(data,'rep')if r['trial_group']!='jointStream'and not r['series'].startswith('shadow')]
    fields='wall_ms single_ms cases_s p50_ms p95_ms p99_ms queue_ms started_ms stopped_ms device_batches dc tran seeded corrected tested reevaluated gpu gpu_dc tr_gpu tr_sent sent accept exec rollback bytes arithmetic_reject max_eta'
    fields+=' same_row rotated meta_bytes less_in less_out reuse_y waitbridge donor'
    fields+=' recorded consulted hints limited relaxed waitguide exhausted'
    fields+=' busy_cores user_s system_s service_s total_cpu_s voluntary involuntary abandoned ceiling attempts pauses repeated signals slow_wake relay_jobs relay_flips mesh_points promoted restrained stopped_mesh rejected_steps'
    keys=['series','pattern','cards','lifecycle','key','math','mode']
    for (tag,),q in group(keep,'series').items():
        opts={r['key']for r in q}
        for k in sorted(opts):
            m=k.split('-')[0]
            refs=[m+'-cpu','t2-cpu','t2-auto']
            if tag.startswith('notify')or tag.startswith('gate'):
                refs+=['g2-ready0','g2-ready1','g2-ready4','x2-ready1','x2-cpu','x2-auto','strict-cpu','strict-auto','g2-engagefixed','g2-engageall']
                if tag.startswith('notify'):refs=[m+'-cpu',k[:-1]+'0',m+'-ready0',m+'-ready1']
            if tag.startswith('trail'):
                refs+=['mc2-cpu','mc2-ready1','uc1-cpu','uc1-ready1','uc8-ready1','uc9-ready1','strict-cpu',
                      'uc1-engagefixed','uc1-engageall','uc1-ready0','uc1-ready4','uc1-alarm4','mc2-alarm4','mc2-throughput']
            if tag.startswith(('mesh','wake')):
                refs+=['m2-ready0','m2-ready1','m2-ready4','m2-cpu','mc2-cpu','g2-cpu','g2-ready1','gc2-ready1',
                       'g2-alarm4','m2-alarm4','m2-engagefixed','m2-engageall','g2-engage','x2-cpu','strict-cpu','strict-auto']
            if tag.startswith('linkWarm'):
                refs+=['x2-tile0','x2-tile3',k[:-2]+'3'if k.endswith('15')else'']
                if k.endswith('tile15'):refs+=['x2-tile7','x2-tile11']
            if tag.startswith('abWarm'):
                refs.append({'x2-fixed':'x2-offroot','x2-nap':'x2-offnap','x2-flow':'x2-offflow'}.get(k,''))
            if m=='strict':refs=['strict-cpu']
            if m=='c2':refs+=['x2-'+k.split('-')[1]]
            if not k.endswith(('cpu','fixed','pinned')):refs+=[m+'-fixed',m+'-pinned',m+'-wait']
            for b in dict.fromkeys(refs):
                if b not in opts or b==k:continue
                for field in (['wall_ms','single_ms']if q[0]['pattern']=='one' else ['wall_ms']):
                    deltas.append(dict(series=tag,**paired(q,k,b,field,'rep','key')))
    for (host,tag),q in group(jobs,'host','series').items():
        bad=[j for j in q if not int(j['match'])]
        audits.append(dict(host=host,series=tag,all_tables=len(q),official=int(q[0]['root']=='publicsrc/task2'),
                 trials=sumv(q,'match'),changed=len(bad),unknown_joins=sum(99-int(x['seeded'])for x in bad),
                 retries=sumv(q,'retries'),max_eta=maxv(q,'eta')))
    verify_dependencies(jobs)
    write('joint_checks',checks);write('joint_audit',audits);write('joint_runs',data);write('joint_requests',jobs)
    write('joint',grouped(keep,keys,fields));write('joint_nodes',grouped(keep,['host']+keys,fields))
    write('joint_effects',deltas)
if __name__=='__main__':results()
