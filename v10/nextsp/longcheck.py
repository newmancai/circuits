"""Re-account slow *unmodified* ngspice solves, independently of the timed run.

A timeout in the five-second screening run is not an iteration failure.
Later convergence is scored against the actual result, even if tighter
integrators prefer the accelerated path. Both comparisons are published.
"""
from summarize import ROOT,read,write,records,digest,group,nums
import sys,io,csv,json,math,re,contextlib
sys.path.insert(0,str(ROOT.parent/'sweep'))
import waves

def score(ref,test):
    m=waves.metrics(ref,test)
    passed=max(m['mae'],m['uniform_mae'])<.001 and min(m['corr'],m['uniform_corr'])>.9
    return dict(exact=int(ref==test),both=int(passed),mae_mV=1000*m['mae'],
        uniform_mV=1000*m['uniform_mae'],corr=min(m['corr'],m['uniform_corr']),peak_mV=1000*m['peak'])
def pair(cases,w):
    scores=[score(c,w)for c in cases]
    return dict(check=int(all(s['both']for s in scores)),worst_mV=max(max(s['mae_mV'],s['uniform_mV'])for s in scores),
                min_corr=min(s['corr']for s in scores),peak_mV=max(s['peak_mV']for s in scores))
def b(z,k):return z.extractfile(k).read()
def merge():
    assert __debug__
    extended={};attempts=[];out=[];agg=[]
    for host,tag in [('g0010','longOriginal'),('g0011','longTest'),('g0011','longFinal'),
                     ('g0011','longExtra'),('g0011','longMore'),('g0010','longNovel'),('g0010','longNovel2'),
                     ('g0010','longConfirm'),('g0010','longConfirm2'),('g0011','longLast'),('g0011','longLast2')]:
        if not (ROOT/f'{host}-{tag}.tgz').is_file():continue
        with read(host,tag)as z:
            for r in records(z,tag+'/runs.csv'):
                s=tag+'/'+r['case']+'/stock/'
                k=r['table'],int(r['idx'])
                status={'0':'converged','1':'aborted','124':'timeout','-2':'interrupted'}[r['status']]
                record=dict(host=host,experiment=tag,series=r['source'],table=k[0],idx=k[1],
                    ms=r['wall_ms'],status=status,deck=digest(b(z,s+'deck.sp')),output_points=r['points'],
                    reported_iterations=r['work']if status=='converged'else '')
                assert k not in extended or (extended[k][0]['status']=='timeout'and extended[k][0]['deck']==record['deck'])
                if status=='aborted':assert b'aborted'in b(z,s+'run.log')
                wave=b(z,s+'wave.out')if status=='converged'else None
                if wave:assert digest(wave)==r['sha']
                extended[k]=record,wave
                attempts.append(record)
    with contextlib.ExitStack()as stack:
        base=stack.enter_context(read('g0010','affected'))
        extras={}
        for series,policy in [('rTest',6),('rFront',6),('rNative',7),('rSafe',9),('rReserve',7),('rBound',9),('rFinal',9),('rReg3',10),('rNovel',9),('rDense',10),('rConfirm',10),('rRate',11),('rLast',11)]:
            tag={'rReg3':'regAffected','rNovel':'newAffected','rDense':'newAffected','rConfirm':'confirmAffected','rRate':'rateAffected','rLast':'rateAffected'}.get(series)
            if tag and not (ROOT/f'g0010-{tag}.tgz').is_file():continue
            if tag and tag not in extras:extras[tag]=stack.enter_context(read('g0010',tag))
            changed=extras.get(tag,base)
            with read('g0010',series)as z:
                meta=json.load(z.extractfile(series+'/manifest.json'))
                primary=meta.get('existing')or series
                runs=[r for r in records(z,series+'/runs.csv')if r['dir']=='b00_1']
                assert all('_regrid-'+str(policy)+'_'in r['arm']for r in runs)
                for r in runs:
                    assert int(r['controls'])>=100-int(r['exact'])
                    if not int(r['controls']):continue
                    name=r['name'];path=series+'/'+name
                    info=json.load(z.extractfile(path+'/input.json'))
                    assert primary not in ('rBound','rSafe')
                    detail=records(z,path+'/b00_1/detail.csv')
                    for d in detail:
                        if not int(d['controls']):continue
                        i=int(d['idx']);key=name,i;fn='test_%03d'%i
                        control=[b(z,path+'/control%03d/'%i+a+'/wave.out')for a in ['gear5','trap5']]
                        orig=primary+'/'+name+'/stock/'
                        cand=b(changed,path+'/b00_1/'+fn+'_tran.out')
                        assert digest(cand)==d['sha'] and bool(int(d['n']))==(i not in info['unscored'])
                        data=dict(series=series,policy=policy,table=name,idx=i,screen_5s='ok',stock_status='converged',
                                  repeat_ms='',restarted=d['restarted'],lost=d['lost'],candidate_sha=d['sha'])
                        stock=None
                        if int(d['n']):stock=b(changed,orig+fn+'_tran.out')
                        elif i in info['timeouts']:
                            data.update(screen_5s='timeout',stock_status='pending')
                            if key in extended:
                                ext,stock=extended[key]
                                assert ext['deck']==digest(b(changed,orig+'%03d.sp'%i))
                                data.update(stock_status=ext['status'],repeat_ms=ext['ms'])
                        else:
                            assert b'aborted'in b(changed,orig+fn+'.log')
                            data.update(screen_5s='aborted',stock_status='aborted')
                        truth=pair(control,cand)
                        assert truth['check']==int(d['verified'])
                        data.update({'candidate_fine_'+k:v for k,v in truth.items()})
                        data.update({'control_pair_'+k:v for k,v in score(*control).items()})
                        if stock:
                            a=score(stock,cand)
                            data.update({'stock_'+k:v for k,v in a.items()})
                            data.update({'stock_fine_'+k:v for k,v in pair(control,stock).items()})
                        out.append(data)
                rr=[q for q in out if q['series']==series]
                compares=[q for q in rr if q['stock_status']=='converged']
                total=100*len(runs)
                steady=total-len(rr)
                assert sum(int(r['exact'])for r in runs)==steady+sum(int(q['stock_exact'])for q in rr if q['screen_5s']=='ok')
                agg.append(dict(series=series,policy=policy,requests=total,steady_exact=steady,
                          screen_timeouts=sum(q['screen_5s']=='timeout'for q in rr),
                          stock_converged=steady+len(compares),stock_aborted=sum(q['stock_status']=='aborted'for q in rr),
                          stock_unresolved=sum(q['stock_status']in ('pending','timeout','interrupted')for q in rr),
                          stock_exact=steady+sum(q['stock_exact']for q in compares),
                          stock_both=steady+sum(q['stock_both']for q in compares),
                          recovered=sum(int(q['restarted'])for q in rr),
                          checked=len(rr),verified=sum(q['candidate_fine_check']for q in rr),
                          worst_mV=max(nums(rr,'candidate_fine_worst_mV')),min_corr=min(nums(rr,'candidate_fine_min_corr')),
                          peak_mV=max(nums(rr,'candidate_fine_peak_mV'))))
    write('long_attempts',attempts);write('long_cases',out);write('long_summary',agg)
    pending={(r['table'],r['idx'])for r in out if r['stock_status']in ('pending','timeout','interrupted')}
    print('Distinct screening timeouts not yet resolved',len(pending))
if __name__=='__main__':merge()
