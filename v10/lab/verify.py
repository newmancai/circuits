"""Offline checks for the measured V2 results. Uses the standard library only."""
import collections as co,sys,math,statistics as st,csv,hashlib
from pathlib import Path as P
if not __debug__:raise RuntimeError('run without -O')
def read(k):return list(csv.DictReader(P('proof',k+'.csv').open(encoding='utf8')))
def near(a,b):return math.isclose(float(a),float(b),rel_tol=1e-10,abs_tol=1e-9)
def sweep():
    logs=read('ng_final_runs')
    groups=co.defaultdict(list);refs={}
    for q in logs:
        key=q['experiment'];groups[key].append(q)
        assert int(q['n'])==100 and int(q['cpu'])==16 and int(q['cards'])==0
        assert int(q['official'])==100
        if key=='share':continue
        assert int(q['native_exact'])==int(q['native_lt_1mv'])==int(q['native_uniform_lt_1mv'])==100
        assert int(q['archive_lt_1mv'])==0
        if key=='stock':continue
        assert int(float(q['checked_points']))==int(float(q['points']))==14050 and float(q['accepted_eta'])<=1e-10 and not int(float(q['retried']))
    assert len(groups)==12 and len(logs)==288
    summary={q['experiment']:q for q in read('ng_final_summary')}
    assert set(groups)==set(summary)
    for k,items in groups.items():
        assert len(items)==24 and co.Counter(q['host']for q in items)=={'g0010':12,'g0011':12}
        assert near(summary[k]['full_ms'],st.median(float(q['full_ms'])for q in items))
    for q in read('ng_final_samples'):
        if q['experiment']=='share':continue
        i=int(q['idx']);assert int(q['official'])==int(q['original_match'])==1
        assert refs.setdefault(i,q['sha'])==q['sha']
    assert len(refs)==100
    for q in read('stage_effects'):
        if q['test']!='ng_final':continue
        def vec(k):
            return {(r['host'],int(r['trial'].split('--')[0])//12):float(r['full_ms'])for r in groups[k]}
        x=vec(q['reference']);y=vec(q['candidate'])
        assert len(x)==24 and set(x)==set(y)
        assert int(q['wins'])==sum(x[j]>y[j]for j in x)
        assert near(q['median_delta_ms'],st.median(x[j]-y[j]for j in x))
    assert len(read('lab_launch_runs'))==56
    assert len(read('lab_shell_runs'))==144
    for q in read('lab_shell_runs'):assert float(q['outer_ms'])>float(q['full_ms'])
    for q in read('lab_launch_runs'):assert float(q['outer_ms'])>float(q['full_ms'])
    for q in read('lab_state_counts'):
        if q['experiment']=='tail15pcheck':
            assert int(q['state_checked'])>0 and int(q['share_clone'])==0
            assert q['plan_shadow']==q['plan_hits']=='138440'
            assert q['schedule_solve']==q['schedule_compared']=='135752'
    for q in read('lab_native'):
        assert int(q['width'])==(16 if q['choice']=='T'else 8)
        assert (int(q['zmm_sites'])>0)==(q['choice']!='Q')
    print('Public100',len(logs),'batches, 100 paired SHA-256 values, stock/share/strict ms',
          *[round(float(summary[k]['full_ms']),3)for k in ('stock','share','tail15pDC')])
def stress():
    for tag in ('pblind','pstage','pstencil','preuse'):
        a=read('plan_'+tag+'_runs')
        n=20 if tag=='preuse'else 40
        for group in set((x['host'],x['method'])for x in a):
            v=[q for q in a if (q['host'],q['method'])==group]
            assert len(v)==n and all(int(x['n'])==int(x['exact'])for x in v)
            assert sum(int(x['n'])for x in v)==(1993 if n==20 else 3995)
            assert all((x['full_ms']!='')==bool(int(x['complete']))for x in v)
            assert all(float(q['accepted_eta'])<=1.e-10 for q in v)
    a=read('plan_pstencil_failures')
    assert len(a)==10 and len({(q['kind'],q['seed'],q['index'])for q in a})==5
    assert all(q['tail15pDC']=='failed_as_stock'for q in a)
    assert len(read('lab_recovery_runs'))==192
    for q in read('quality_qtrial_summary'):
        if q['method']=='opWarm':assert int(q['n'])-int(q['both'])==94
        if q['method']=='opWarmStrict':assert int(q['n'])-int(q['both'])==34
    a=read('field_distinct')
    assert next(q['extra_other_case']for q in a if q['phase']=='tran'and q['key']=='IV')=='0'
    print('Stress pairs, missing references, diagnostic variants OK')
def traffic():
    for name,n in [('arrival',208),('traffic',320),('latency',560)]:
        q=read(name+'_extra');assert len(q)==n
        for x in q:
            assert 0<float(x['drain_ms'])<=float(x['full_ms'])and near(float(x['full_ms'])-float(x['last_release_ms']),x['drain_ms'])
            assert not x.get('peak')or int(x['peak'])<=16
        for line in read(name+'_summary'):
            a=[float(v['full_ms'])for v in q if v['tag']==line['tag'] and v['experiment']==line['experiment']]
            assert len(a)==int(line['reps']) and near(line['full_ms'],st.median(a))
    print('Arrival gates and latency summaries OK')
def launcher():
    a=read('lab_native_runs')
    assert len(a)==120
    b=read('ng_native_runs')
    assert len(b)==len(a)
    for x in b:
        assert x['official']=='100'
        if x['experiment']!='share':assert x['native_exact']=='100'
    for q in read('lab_native_summary'):
        k=q['experiment']
        rows=[x for x in a if x['experiment']==k]
        assert len(rows)==24
        assert near(q['outer_ms'],st.median(float(x['outer_ms'])for x in rows))
        for x in rows:
            assert near(x['outer_ms'],(int(x['end_ns'])-int(x['start_ns']))*1.e-6)
            assert float(x['full_ms'])<float(x['outer_ms'])
    rows=read('lab_native_inputs')
    assert len(rows)==16 and len({q['plan']for q in rows})==8 and all(q['exact']=='100'for q in rows)
    failed=read('lab_native_rejected')
    assert len(failed)==12 and all(int(q['code'])for q in failed)
    print('CLI timers, fresh input checks and six rejection cases OK')
def cpu():
    a=read('cpu_more_runs');assert len(a)==648
    assert all(q['ok']=='1' and float(q['eta'])<=1.e-10 and float(q['rel2'])<=1.e-6 for q in a)
    x=read('cpu_more_public')
    assert len(x)==9 and all(float(q['single_vs_io'])>1 for q in x)
    assert sum(float(q['single_vs_proxy'])>1 for q in x)==6
    pairs=[q for q in read('cpu_pair_runs')if int(q['block'])>=0]
    assert len(pairs)==720 and all(float(q['pass'])==1 for q in pairs)
    cb=[q for q in read('cpu_pair_summary')if q['method']=='cb']
    assert len(cb)==9 and sum(float(q['saved'])==0 for q in cb)==7
    assert len(read('lab_cost_crossings'))==9
    print('Public9',len(a),'CPU processes,',len(pairs),'matched factor+solve pairs, hot GM',round(st.geometric_mean(float(q['single_vs_io'])for q in x),4))
if __name__=='__main__':
    for key in (sys.argv[1:]or ['cpu','traffic','stress','sweep','launcher']):{'cpu':cpu,'traffic':traffic,'sweep':sweep,'stress':stress,'launcher':launcher}[key]()
    print('LAB_VERIFIED')
