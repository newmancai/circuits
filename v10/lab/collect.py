"""The second timer encloses a clean shell and interpreter. Audit each boundary."""
import sys,tarfile,csv,json,hashlib,statistics as st,collections
from pathlib import Path as P
sys.path.insert(0,str(P('fieldlab').resolve()))
from audit import check,audit,effects
import clean
def outer():
    rows=check('launch','ng_launch')
    process=[];summary=[]
    for h in audit.nodes:
        with tarfile.open(h+'-launch.tgz')as f:
            q=list(csv.DictReader(f.extractfile('launch/process.csv').read().decode().splitlines()))
        for p in q:
            assert p['host']==h
            line,=[x for x in rows if x['host']==h and x['trial']==p['trial']]
            assert abs(float(line['full_ms'])-float(p['full_ms']))<1.e-7
            assert int(line['cpu'])==16 and p['experiment']==line['experiment']
            assert float(p['outer_ms'])>float(p['full_ms']) and line['official']=='100'
            if p['experiment']!='share':assert line['native_exact']=='100'
            process.append(p)
    assert len(process)==len(rows)
    fast='tail15pDC'
    for k in sorted(set(x['experiment']for x in process)):
        cases=[x for x in process if x['experiment']==k]
        alt=[x for x in process if x['experiment']==fast]
        keys=lambda x:(x['host'],x['block'])
        assert sorted(map(keys,cases))==sorted(map(keys,alt))
        u={keys(x):float(x['outer_ms']) for x in alt}
        a=[float(x['outer_ms'])/u[keys(x)]for x in cases]
        summary.append(dict(experiment=k,n=len(cases),beats=sum(q>=1. for q in a),ratio=st.median(a),
            **{m:st.median(float(x[m])for x in cases)for m in ('outer_ms','outside_ms','full_ms')}))
    audit.out('lab_launch_runs',process);audit.out('lab_launch_summary',summary)
    for r in summary:print(r['experiment'],*[round(r[i],3)for i in ('outer_ms','full_ms','outside_ms','ratio')])
def nopilot():
    rows=check('op2','ng_opcomb')
    assert len(rows)==66
    audit.out('lab_op_effects',list(effects.effects('ng_opcomb',[('opBare','opFull'),('opBare','opDirect'),('opLocal','opPeer'),('opBare','opWarm'),('opWarm','opWarmStrict'),('tail15pDC','opPeer')])))
def launchers(tag='lrun'):
    rows=check(tag,'ng_shell')
    trials=[];data={};results=[]
    for h in audit.nodes:
        with tarfile.open(h+'-'+tag+'.tgz')as f:
            for q in csv.DictReader(f.extractfile(tag+'/process.csv').read().decode().splitlines()):
                key=q['experiment'];run=q['trial']
                assert q['host']==h and int(run.split('--')[0])//8==int(q['block'])
                x,=[r for r in rows if r['host']==h and r['trial']==run]
                assert (h,q['block'],key)not in data and x['experiment']==key
                assert x['cpu']=='16'and x['official']=='100'
                if key.removeprefix('full_')!='share':assert x['native_exact']=='100'
                s=f.extractfile(tag+'/'+run+'/shell.log').read()
                if not key.startswith('full_'):assert b'VERIFIED_CLIENT'in s and x['exe_sha'].encode() in s
                assert 0<float(x['full_ms'])==float(q['full_ms'])<float(q['outer_ms'])
                trials.append(q)
                data[h,q['block'],key]=q
    assert len(trials)==len(rows)==144
    for name in ['stock','share','kf','tail15pDC']:
        pairs=[(data[h,str(b),'full_'+name],data[h,str(b),name])for h in audit.nodes for b in range(9)]
        save=[float(x['outer_ms'])-float(y['outer_ms'])for x,y in pairs]
        result=dict(variant=name,n=len(pairs),paired_save=st.median(save),wins=sum(v>0 for v in save))
        for j,kind in enumerate(('simulate','quick')):
            for field in ('outer_ms','full_ms','outside_ms'):
                result[kind+'_'+field]=st.median(float(p[j][field])for p in pairs)
        results.append(result)
        print(name,*[round(v,3)for v in list(result.values())[1:]])
    audit.out('lab_shell_runs',trials);audit.out('lab_shell_summary',results)
def stage():
    results=[]
    for tag in ['frozen','ablated']:
        for h in audit.nodes:
            with tarfile.open(h+'-'+tag+'.tgz','r|gz')as z:
                for f in z:
                    if not f.name.endswith('/result.json'):continue
                    trial=P(f.name).parent.name;k=trial.split('--')[-1]
                    if k not in ('tail15pDC','tail15pDCcheck','tail15p','tail15pcheck','flow15pDC'):continue
                    r=json.loads(z.extractfile(f).read())
                    ref,=[q for q in audit.readcsv('lab_clean')if q['host']==h and q['test']=='clean1']
                    assert r['exe_sha']==ref['hash'] and r['cores']==list(range(32,48))
                    def n(key):return sum(int(x.get(key,0))for x in r['runs'])
                    info={w:n(w)for w in 'state_hits state_checked state_pad state_paired state_ordered schedule_exec schedule_ok schedule_solve schedule_compared plan_calls plan_hits plan_shadow share_clone schedule_cuts'.split()}
                    assert info['state_hits']>0 and info['state_paired']>0 and info['state_ordered']==0
                    assert info['share_clone']==(6 if 'DC'in k else 0)
                    if 'check'in k:
                        assert info['state_checked']>0 and n('schedule_solve')==n('schedule_compared')>0 and n('plan_hits')==n('plan_shadow')>0
                    if not n('share_clone'):
                        assert n('plan_calls')==138448 and n('plan_hits')==138440
                        assert n('schedule_exec')==135758 and n('schedule_ok')==135752
                    results.append(dict(tag=tag,host=h,trial=trial,experiment=k,inherited=int(n('share_clone')>0),**info))
    audit.out('lab_state_counts',results)
    print(len(results),'standalone guard records')
def latency():
    extra=audit.readcsv('latency_extra')
    results=[]
    for t in sorted(set(x['tag']for x in extra)):
        measures={}
        for h in audit.nodes:
            subset=sorted([x for x in extra if x['host']==h and x['tag']==t],key=lambda x:x['trial'])
            width=len(set(x['experiment']for x in subset))
            assert width==14 and len(subset)==5*width
            for j,q in enumerate(subset):
                assert j==int(q['trial'].split('--')[0])
                key=h,j//width,q['experiment']
                assert key not in measures;measures[key]=q
        for baseline in ('pin','queue','cut','adapt'):
            for field in ('full_ms','p99_response','p99_queue'):
                pairs=[(float(measures[h,b,baseline][field]),float(measures[h,b,'ageDC'][field]))for h in audit.nodes for b in range(5)]
                results.append(dict(tag=t,baseline=baseline,candidate='ageDC',field=field,n=len(pairs),
                   better=sum(a>b for a,b in pairs),median_delta=st.median(a-b for a,b in pairs),
                   median_original=st.median(a for a,b in pairs),median_new=st.median(b for a,b in pairs)))
    audit.out('lab_age_pairs',results)
    print(len(results),'response and queue comparisons')
if __name__=='__main__':
    for key in (sys.argv[1:]or ['clean','outer','stage','latency','op','shell']):
        {'clean':clean.check,'outer':outer,'stage':stage,'latency':latency,'op':nopilot,'shell':launchers}[key]()
