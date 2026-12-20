"""Compare fresh stock and strict outputs, across two integration methods.
Also cross-check all original inputs against the first failure investigation.
"""
from pathlib import Path as P
import sys,tarfile,hashlib,json,csv,statistics as st
import numpy as np
sys.path.insert(0,str(P('evidence').resolve()))
import task2 as au
def main(tag='rhold'):
    checks=[];cross={};events=[];files=[]
    for h in au.nodes:
        path=P(f'{h}-{tag}.tgz')
        files.append(dict(host=h,tag=tag,sha256=au.digest(path),bytes=path.stat().st_size))
        with tarfile.open(path)as z:
            def read(n):return z.extractfile(tag+'/'+n).read()
            point=json.loads(read('inputs.json'))
            assert [(q['seed'],q['index'])for q in point]==[(4497650,22),(4798492,87),(5667629,28),(5770682,77),(9682208,90)]
            expected={int(x['seed']):x['input_sha'] for x in au.readcsv('plan_pstencil_runs') if x['host']==h and x['method']=='stock' and not int(x['complete'])}
            assert len(expected)==len(point)
            for q in point:
                seed=q['seed']
                assert au.sha(read(f'local{seed}/public100.sp'))==q['table_sha']==expected[seed]
            cases=point+[dict(index=i,seed=0) for i in (1,50,100)]
            waves={}
            for event in json.loads(read('diag.json')):
                assert event['valid']and sum(event['ready'])==8
                settings=event['mode'];solver=event['trial'];name=settings+'--'+solver+'/'
                code=read(name+'001.sp').decode()
                assert '.options '+event['settings']+'\n'in code and '.tran 1e-09 5e-05 0 '+event['maxstep']+'\n'in code
                result=json.loads(read(name+'result.json'))
                assert result['host'].split('.')[0]==h and result['cores']==list(range(80,96))and len(result['runs'])==8
                for i,q in enumerate(result['runs'],1):
                    raw=read(name+f'test_{i:03d}_tran.out')
                    case=cases[i-1];key=(settings,i)
                    assert q['idx']==i
                    assert cross.setdefault(key,au.sha(raw))==au.sha(raw)
                    if solver=='stock':
                        waves[key]=np.array(au.text(raw))
                        assert abs(waves[key][0,-1]-5e-5)<1e-12
                    else:
                        assert solver=='tail15pcheck'
                        assert q['checked_points']==q['points']and q['no_solve']==0 and q['accepted_eta']<=1e-10
                        assert q['schedule_solve']==q['schedule_compared'] and q['plan_hits']==q['plan_shadow']
                    events.append(dict(host=h,variant=settings,method=solver,case=case['seed'],idx=case['index'],points=q['points'],
                        eta=q.get('accepted_eta',''),retried=q.get('retried',''),iters=q['total_iters'],wave=au.sha(raw),batch_ms=result['full_ms']))
            for reference in ['gear6','trap6']:
                for opt in ['gear2','gear4','gear5','gear6','trap5','trap6']:
                    if opt==reference:continue
                    for i,k in enumerate(cases,1):
                        m,c,p,u,v=au.measures(waves[reference,i],waves[opt,i])
                        checks.append(dict(host=h,case=k['seed'],idx=k['index'],reference=reference,candidate=opt,
                          mae_mV=m*1000,peak_mV=p*1000,uniform_mV=u*1000,corr=c,uniform_corr=v))
    assert len(events)==192 and len(cross)==48 and len(checks)==160
    au.out('lab_recovery_runs',events);au.out('lab_recovery_pairs',checks);au.out('lab_recovery_archives',files)
    for opt in ('gear2','gear4','gear5','trap5','trap6'):
        data=[q for q in checks if q['case']and q['reference']=='gear6' and q['candidate']==opt]
        print(opt,*[round(max(x[k]for x in data),6)for k in ['mae_mV','uniform_mV','peak_mV']],min(x['corr']for x in data))
if __name__=='__main__':main()
