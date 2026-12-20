"""Rebuild the result tables from the archived, per-run measurements.
Python >=3.10, standard library only. Does not access a network or a GPU.
Summaries exclude explicit warmups. Single-pass scans retain every case.
Use raw CSV values for downstream analysis. Repetitions are not new inputs.
"""
from pathlib import Path as P
import csv,io,hashlib,json,tarfile,collections,statistics as st,random,math,os
ROOT=P(__file__).resolve().parent
OUT=ROOT/('recomputed/tables'if os.getenv('NX_COPY_RESULTS')=='1'else 'tables')
HOSTS=('g0010','g0011')
def digest(b):return hashlib.sha256(b).hexdigest()
def records(z,k):return list(csv.DictReader(io.TextIOWrapper(z.extractfile(k),encoding='utf8')))
def read(h,tag):
    return tarfile.open(ROOT/f'{h}-{tag}.tgz')
def write(name,rows):
    assert rows
    keys=list(dict.fromkeys(k for r in rows for k in r))
    OUT.mkdir(exist_ok=True,parents=True)
    with (OUT/(name+'.csv')).open('w',encoding='utf8',newline='')as f:
        w=csv.DictWriter(f,keys,lineterminator='\n');w.writeheader();w.writerows(rows)
    print(f'{name:<20} {len(rows):5d} rows')
def group(q,*keys):
    d=collections.defaultdict(list)
    for r in q:d[tuple(r[k]for k in keys)].append(r)
    return d
def nums(g,k):return [float(x[k])for x in g if x.get(k,'')!='']
def med(g,k):
    a=nums(g,k);return round(st.median(a),6)if a else ''
def maxv(g,k):return max(nums(g,k),default='')
def minimum(g,k):return min(nums(g,k),default='')
def sumv(g,k):return int(sum(nums(g,k)))
def subset(rows,trial='trial'):return [r for r in rows if int(r[trial])>=0]
def grouped(rows,keys,fields):
    summary=[]
    for values,g in group(rows,*keys).items():
        r=dict(zip(keys,values))
        r.update(replicates=len(g),**{k:med(g,k)for k in fields.split()})
        summary.append(r)
    return summary
def paired(g,method,reference,metric,rep='trial',label='variant'):
    x={(a['host'],a[rep]):float(a[metric])for a in g if a[label]==method}
    y={(a['host'],a[rep]):float(a[metric])for a in g if a[label]==reference}
    assert len(x)>0 and x.keys()==y.keys()
    ratios={h:[y[h,r]/x[h,r]for k,r in sorted(y)if k==h]for h in sorted({h for h,r in x})}
    data=sum(ratios.values(),[]);rng=random.Random(592026)
    # Resample complete randomized blocks within each node. No matrix-level
    # or hardware-population inference from these intervals.
    boot=sorted(st.median(sum((rng.choices(q,k=len(q))for q in ratios.values()),[]))for _ in range(5000))
    return dict(method=method,reference=reference,clock=metric,pairs=len(data),wins=sum(q>1 for q in data),
                speedup=round(st.median(data),5),q025=round(boot[125],5),q975=round(boot[4874],5))
def public():
    raw=[];signature=set();checks=[];effects=[]
    for tag in ['prR','prW','real']:
        for h in HOSTS:
            if not (ROOT/f'{h}-{tag}.tgz').is_file():continue
            with read(h,tag)as z:
                run=records(z,tag+'/runs.csv')
                assert all(int(v['exact'])==100 and int(v['points'])==14050 for v in run)
                arms=list(dict.fromkeys(v['arm']for v in run))
                labels=['stock','v2','cpu','dc','pinned_dc','recover']+(['legacy']if tag=='prR'else ['flow','always'])
                assert len(arms)==len(labels)
                for v in run:
                    signature.add(v['signature'])
                    assert float(v.get('eta')or 0)<1.e-10
                    if int(v['trial'])>=0:raw.append(dict(host=h,series=tag,variant=labels[arms.index(v['arm'])],**v))
                for r in run:
                    if int(r['trial'])<0 or tag=='prR':
                        q=records(z,tag+'/'+r['batch']+'/cases.csv')
                        assert len(q)==100 and digest(''.join(x['sha']for x in q).encode())==r['signature']
                for mode in ['stock','cuda','flow']:
                    path=ROOT/'checks'/h/tag/mode/'summary.json'
                    if not path.is_file():continue
                    info=json.loads(path.read_text(encoding='utf8'));assert info['signature']in signature
                    checks.append(dict(host=h,series=tag,method=mode,**info))
        g=[x for x in raw if x['series']==tag]
        if not g:continue
        for method in (['dc']if tag=='prR'else ['dc','flow']):
            for base in ['stock','v2','cpu','pinned_dc']:
                effects.append(dict(series=tag,**paired(g,method,base,'full_ms')))
    assert len(signature)==1
    write('public_trials',raw)
    metrics='full_ms outer_ms prep_ms exact retries points dc tran gpu sent rollback bytes'
    table=grouped(raw,['series','host','variant'],metrics)
    for r in table:
        g=[q for q in raw if all(r[k]==q[k]for k in ['host','series','variant'])]
        r.update(max_eta=maxv(g,'eta'),min_ms=minimum(g,'full_ms'),max_ms=maxv(g,'full_ms'))
    write('public',table);write('accuracy',checks)
    return effects
def math_trials():
    q=[]
    for h in HOSTS:
        for tag,path in [('rMath','rMath'),('cap10','cs10'),('priority','priority'),('patchA','patchA'),('qr2','qr2tail'),('qr2','qr2stall')]:
            file=ROOT/f'{h}-{tag}.tgz'
            if not file.exists():continue
            with read(h,tag)as z:
                for r in subset(records(z,path+'/runs.csv')):
                    q.append(dict(host=h,experiment=path,**r))
    keys='full_ms outer_ms dc tran exact stock uniform both retries clones early points gpu proof bytes maxcase'
    write('experiments',grouped(q,['experiment','arm'],keys))
    write('experiments_host',grouped(q,['experiment','host','arm'],keys))
def accuracy():
    with read('g0010','fidelity')as z:q=records(z,'fidelity/metrics.csv')
    out=[]
    for (base,method),g in group(q,'reference','test').items():
        out.append(dict(reference=base,candidate=method,rows=len(g),mae_mV=st.median(nums(g,'mae'))*1000,
                  uniform_mV=st.median(nums(g,'uniform_mae'))*1000,peak_mV=st.median(nums(g,'peak'))*1000,
                  max_uniform_mV=maxv(g,'uniform_mae')*1000,both=sum(max(float(x['mae']),float(x['uniform_mae']))<.001
                  and min(float(x['corr']),float(x['uniform_corr']))>.9 for x in g)))
    write('controls',out)

def scans():
    rows=[];difficult=[];hashes={}
    for tag in ['rTest','rFront','rCap']:
        for h in HOSTS:
            with read(h,tag) as z:
                q=records(z,tag+'/runs.csv')
                assert len(q)=={'rTest':120,'rFront':180,'rCap':120}[tag]
                for r in (subset(q)if tag=='rCap'else q):
                    name=r['name']
                    k=tag+'/'+name+'/'+r['dir']+'/detail.csv'
                    changed=records(z,k)
                    assert len(changed)==100 and int(r['verified'])==int(r['controls'])
                    assert int(r['exact'])==sum(int(v['exact']or 0)for v in changed)
                    assert int(r['n'])+int(r['stock_bad'])==100
                    assert sum(int(v['passboth']or 0)for v in changed)==int(r['both'])
                    assert digest(''.join(v['sha']for v in changed).encode())==r['signature']
                    key=tag,name
                    assert hashes.setdefault(key,r['signature'])==r['signature']
                    variant=('verify'if '_verify-'in r['arm']else 'pinned' if '_gpu-1' in r['arm']else 'dynamic' if '_gpu-'in r['arm']else 'cpu')
                    row=dict(host=h,series=tag,variant=variant,domain=name if tag=='rCap'else tag,**r)
                    rows.append(row)
                    if h=='g0010'and variant=='dynamic'and int(r['trial'])<=0:
                        for v in changed:
                            if v['controls']=='1':
                                assert int(v['verified'])==1
                                difficult.append(dict(series=tag,table=name,**v))
    result=[]
    for key,block in group(rows,'host','domain','variant').items():
        res=dict(zip(('host','domain','variant'),key))
        for k in ['n','exact','both','stock_bad','stock_timeout','controls','verified','restarted']:
            res[k]=sumv(block,k)
        for k in ['full_ms','outer_ms','gpu','clones','work','retry']:res[k]=med(block,k)
        res.update(tables=len(block),attempted=len(block)*100,max_eta=maxv(block,'eta'))
        result.append(res)
    write('scan',result)
    write('recovered',difficult)
    write('scan_trials',rows)
def followup():
    rows=[];alerts=[];timings=[];signatures={}
    for tag in ['rFix','rFresh','rNative','rSafe','rReserve','rBound','rFinal','rNovel','rDense','rConfirm','rRate','rReg1','rReg2','rReg3','rLast']:
        for h in HOSTS:
            if not (ROOT/f'{h}-{tag}.tgz').exists():continue
            with read(h,tag)as z:
                q=records(z,tag+'/runs.csv')
                info=json.load(z.extractfile(tag+'/manifest.json'))
                assert len(q)==len(info['inputs'])*len(info['methods'])*(1+info['reps'])
                for v in q:
                    if info['reps'] and int(v['trial'])<0:continue
                    key=tag,v['name'],v['arm']
                    assert signatures.setdefault(key,v['signature'])==v['signature']
                    assert int(v['stock_bad'])+int(v['n'])==100 and float(v['eta'])<=1.e-10
                    data=records(z,tag+'/'+v['name']+'/'+v['dir']+'/detail.csv')
                    assert len(data)==100 and digest(''.join(r['sha']for r in data).encode())==v['signature']
                    assert sum(int(r['exact']or 0)for r in data)==int(v['exact'])
                    assert sum(int(r['passboth']or 0)for r in data)==int(v['both'])
                    label=dict(series=tag,host=h,index=info['methods'].index(v['arm']),arm=v['arm'])
                    for r in data:
                        if r['controls']=='1':
                            alerts.append(dict(**label,table=v['name'],**r))
                    rows.append(dict(**label,**{k:a for k,a in v.items() if k!='arm'}))
    for key,g in group(rows,'series','host','index','arm').items():
        clocks=dict(zip(['series','host','index','arm'],key))
        for k in 'n exact both controls verified restarted stock_bad stock_timeout lost retry'.split():clocks[k]=sumv(g,k)
        timings.append(dict(**clocks,completed=100*len(g),full_ms=med(g,'full_ms'),outer_ms=med(g,'outer_ms'),
             max_ms=maxv(g,'full_ms'),max_eta=maxv(g,'eta')))
    write('followup',timings);write('followup_rows',alerts);write('followup_trials',rows)
def regression():
    out=[]
    for h in HOSTS:
        for baseline,current in [('rSafe','rReg1'),('rBound','rReg2'),('rFinal','rReg3'),('rNovel','rDense'),('rConfirm','rRate'),('rLast','rLast')]:
            with read(h,baseline)as a,read(h,current)as b:
                q=records(a,baseline+'/runs.csv')
                p=records(b,current+'/runs.csv')
                f={x['name']:x for x in q if x['dir']==('b00_2'if baseline=='rLast'else 'b00_1')}
                for i in range(3):
                    arm=[x for x in p if x['dir']=='b00_'+str(i)]
                    assert len(arm)==len(f)
                    changes=[x['name']for x in arm if x['signature']!=f[x['name']]['signature']]
                    out.append(dict(host=h,baseline=baseline,experiment=current,variant=i,requests=len(f)*100,
                         changes=len(changes),changed_tables=' '.join(changes),baseline_ms=sum(nums(f.values(),'full_ms')),
                         current_ms=sum(nums(arm,'full_ms')),baseline_max=maxv(f.values(),'full_ms'),current_max=maxv(arm,'full_ms'),
                         controls=sumv(arm,'controls'),verified=sumv(arm,'verified')))
    write('regression',out)
def multi():
    rows=[];impact=[]
    for tag in ['m2','m3','q2','q4','sticky','pc4','flowA','flowB','flowC','flowD','finalMulti','flowE']:
        for h in HOSTS:
            if not (ROOT/f'{h}-{tag}.tgz').exists():continue
            with read(h,tag)as z:
                for k in z.getnames():
                    if not k.endswith('/runs.csv'):continue
                    key=k.split('/')[0];cfg=json.load(z.extractfile(key+'/config.json'))
                    for q in subset(records(z,k),'rep'):
                        assert int(q['exact'])==int(q['both'])==int(q['n'])
                        assert int(q['retries'])==0 and float(q['eta'])<=1e-10
                        rows.append(dict(series=tag,host=h,budget=len(set(cfg['cores']))*16,
                                 kind=cfg['kind'],arrival=','.join(map(str,cfg['arrival'])),visible=cfg['cards'],**q))
    for (tag,n),block in group(rows,'series','visible').items():
        choices=set(x['policy']for x in block)
        for v,ref in [('flow','v2'),('flow','fixedpatch'),('flow','guided'),('flow','patch3'),('candidate','trans'),
                      ('dynamic','static'),('patch3','patch0'),('trans','guided'),('cut','flow')]:
            if v in choices and ref in choices:impact.append(dict(series=tag,cards=n,**paired(block,v,ref,'wave_ms','rep','policy')))
    keys='wave_ms throughput p50_dispatch p95_dispatch p99_dispatch max_response gpu move bytes hit used'
    cols=['series','budget','kind','arrival','visible','n','policy']
    write('multi',grouped(rows,cols,keys))
    write('multi_host',grouped(rows,cols+['host'],keys))
    write('multi_trials',rows)
    return impact
def streams():
    samples=[];batches=[];impact=[]
    for tag in ['queueB','lifecycle','startupA','startupB','startupC','queueC','queueD','queueE','queueF','finalQueue','coldFinal','cold8','cold16','cold24','cold4','oneBoot','twoBoot','coldOne8','coldOne12','coldOne16','coldBurst','coldBurst2','coldSix','coldSix2','napA','napB','napC','coldOne','smokeA']:
        for h in HOSTS:
            if not (ROOT/f'{h}-{tag}.tgz').is_file():continue
            with read(h,tag)as z:
                info=json.load(z.extractfile(tag+'/config.json'))
                for v in subset(records(z,tag+'/runs.csv'),'rep'):
                    assert int(v['verified'])==int(v['controls']) and int(v['comparable'])==int(v['exact'])==int(v['both'])
                    assert int(v['timeout'])==0 and float(v['max_eta'])<=1e-10
                    samples.append(dict(series=tag,host=h,cards=info['cards'],pattern=info['pattern'],**v))
                    q=records(z,tag+'/'+v['path']+'/checked.csv')
                    assert sum(int(r['exact'])for r in q)==int(v['exact'])
                    for r in q:batches.append(dict(series=tag,host=h,mode=v['mode'],rep=v['rep'],**r))
    for (tag,),block in group(samples,'series').items():
        assert len(set(r['signature']for r in block))==1
        choices=set(x['mode']for x in block)
        for v in sorted(choices-{'cpu','dc','fixed','check','v2'}):
            for ref in ['cpu','dc','fixed','all','flow','v2']:
                if v==ref or ref not in choices:continue
                for k in ['wall_ms','p99_ms']:impact.append(dict(series=tag,**paired(block,v,ref,k,'rep','mode')))
    cols=['series','pattern','cards','n','mode','life']
    fields='wall_ms started_ms stopped_ms queue_ms p50_ms p95_ms p99_ms cases_s device_batches tr_on tr_off gpu bytes retries comparable exact verified pauses repeated leads lead_ns'
    write('streams',grouped(samples,cols,fields));write('streams_host',grouped(samples,cols+['host'],fields))
    write('stream_trials',samples);write('requests',batches)
    return impact
def cold():
    rows=[]
    for h in HOSTS:
        for tag in ['seriesJ','autoR','autoB']:
            if not (ROOT/f'{h}-{tag}.tgz').is_file():continue
            with read(h,tag) as z:
                info=records(z,tag+'/batches.csv')
                assert all(r['exact']=='100'for r in info)
                for v in records(z,tag+'/runs.csv'):rows.append(dict(series=tag,node=h,**v))
    write('serial',grouped(rows,['series','node','n','mode'],'session_ms gpu_batches first_ms ready_observed_ms shutdown_ms throughput'))
def main():
    if not __debug__:raise RuntimeError('Python assertions must be enabled')
    effects=public()
    math_trials();accuracy();cold();scans();followup();regression();effects+=multi()+streams()
    write('effects',effects)
if __name__=='__main__':main()
