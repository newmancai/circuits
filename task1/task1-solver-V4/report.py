"""Reconstruct the paired table directly from raw logs in both node archives."""
from pathlib import Path
import os,re,statistics as st,tarfile
from scores import root,read,write,targets
os.chdir(root)
nodes=('g0010','g0011')
cases=[r['case'] for r in read('sources.csv')]
def files(path):
    with tarfile.open(path) as z:
        return {m.name:z.extractfile(m).read().decode(errors='replace') for m in z if m.isfile()}
def values(line):
    return {k:v for k,v in re.findall(r'([\w]+)=([^ \n]+)',line)}
def one(txt):
    rows=txt.strip().splitlines()
    assert rows[-1].startswith('PASS'),rows[-1]
    tests=[values(l) for l in rows if l.startswith("eta=")]
    out={k:max(float(t[k]) for t in tests) for k in ('rel2','eta','component')}
    assert out['rel2']<=1.e-6 and out['eta']<=1.e-10
    if rows[-1]=='PASS':
        first=float(next(l for l in rows if l.startswith('first ')).split()[-1])
        timings=[l.split() for l in rows if l.startswith('trial ') and int(l.split()[1])>=0]
        resident,io=(st.median(float(x[j]) for x in timings) for j in (-2,-1))
    else:
        a=values(rows[-1]); first=float(a['first'])
        timings=[values(l) for l in rows if l.startswith('trial ') and int(l.split()[1])>=0]
        resident,io=(st.median(float(x[j]) for x in timings) for j in ('resident','io'))
        assert abs(first*.005+io-float(a['proxy']))<2e-6
    probe=next((values(l) for l in rows if l.startswith('probe ')),{})
    out.update(trials=len(timings),checks=len(tests),resident=resident,io=io,first=first,proxy=.005*first+io,
        factor_forward=float(probe.get('factor_forward_ms',-1)),backward=float(probe.get('backward_ms',-1)))
    return out
def checkdev():
    raw=files('audit.tgz')
    check=[]
    for c in cases:
        host=raw[f'smoke/host-{c}-1.log']
        assert 'AUDIT_PASS' in host and 'PASS mode=host' in host
        vendor=raw[f'smoke/vendor-{c}-1.log']
        assert 'code=98' in vendor
        plan=values(next(x for x in host.splitlines() if x.startswith('plan ')))
        check.append(dict(case=c,**plan,host='exact',CKTSO_GPU='init_error_98',search=one(raw[f'search/search-{c}-1.log'])['resident']))
    write('structure.csv',check)
    seq=[]
    for node in nodes:
        logs=files(f'{node}-dev.tgz')
        for c in cases:
            for test in ('scaled','changed'):
                x=one(logs[f'{test}/auto-{c}-1.log'])
                seq.append(dict(node=node,case=c,seq=test,max_rel2=x['rel2'],max_eta=x['eta'],checks=x['checks']))
    print('dev',len(seq),'rel2',max(r['max_rel2'] for r in seq),'eta',max(r['max_eta'] for r in seq))
    write('sequence_early.csv',seq)
def paired():
    target=targets()
    data=[];seq=[]
    for node in nodes:
        dev=files(f'{node}-dev.tgz')
        raw=files(f'{node}-results.tgz')
        assert node in raw['paired/env'] and raw['paired/hashes'].count(': OK')==len(cases)
        assert 'FAIL' not in raw['verify.out'] and 'busy before' not in raw['verify.out']
        for c in cases:
            for kind,sub in [('cu08','paired'),('cu10','paired'),('auto','paired'),('cpu','cpu48'),('gpu','v1'),('dots','v2')]:
                logs=raw if sub=='paired' else dev
                if kind=='dots' and f'{sub}/{kind}-{c}-1.log' not in logs:continue
                for i in range(1,2 if sub=='v1' else 4):
                    rec=one(logs[f'{sub}/{kind}-{c}-{i}.log'])
                    assert rec['trials']==(3 if sub=='v1' else 7)
                    data.append(dict(node=node,case=c,backend=kind,process=i,**rec))
            for test in ('scaled','changed'):
                key=f'{test}2/auto-{c}-1.log'
                if key in raw:rec=one(raw[key])
                else:rec=one(dev[f'{test}/auto-{c}-1.log'])
                assert rec['trials']==3
                seq.append(dict(node=node,case=c,seq=test,max_rel2=rec['rel2'],max_eta=rec['eta'],checks=rec['checks']))
    write('runs.csv',data);write('sequence.csv',seq)
    print('sequence',len(seq),max(r['max_rel2'] for r in seq),max(r['max_eta'] for r in seq))
    report=[]
    for c in cases:
        def metric(k,f='resident'):
            meds=[]
            for node in nodes:
                rows=[r[f] for r in data if r['case']==c and r['backend']==k and r['node']==node]
                if not rows:return ''
                meds.append(st.median(rows))
            return round(st.mean(meds),6)
        result=dict(case=c,target=target[c],v1=metric('gpu'),v2=metric('dots'),auto=metric('auto'),
            cu08=metric('cu08'),cu10=metric('cu10'),cpu48=metric('cpu','io'),auto_io=metric('auto','io'),
            cu08_io=metric('cu08','io'),cu10_io=metric('cu10','io'),auto_first=metric('auto','first'),
            proxy=metric('auto','proxy'),cu08_proxy=metric('cu08','proxy'),cu10_proxy=metric('cu10','proxy'),
            cpu48_proxy=metric('cpu','proxy'),factor_forward=metric('auto','factor_forward'),backward=metric('auto','backward'))
        result['gpu_speedup']=round(min(result['cu08'],result['cu10'])/result['auto'],5)
        result['proxy_over_target']=round(result['proxy']/target[c],5)
        print(' '.join(map(str,result.values())))
        report.append(result)
    write('results.csv',report)
    print('geo speedup',st.geometric_mean(r['gpu_speedup'] for r in report),'relative cost',st.geometric_mean(r['proxy_over_target'] for r in report))
    print('auto max rel',max(r['rel2'] for r in data if r['backend']=='auto'))
def v4():
    by_case={r['case']:r for r in read('results.csv')}
    allrows=[];seq=[]
    for node in nodes:
        batch=files(f'{node}-levels.tgz')
        for c in cases:
            for proc in (1,2,3):
                text=batch[f'fourth/v4/levels-{c}-{proc}.log']
                a=one(text);assert a['trials']==7
                bands=values(next(l for l in text.splitlines() if l.startswith('bands ')))
                allrows.append(dict(node=node,case=c,process=proc,**a,**bands))
            for test in ('variable','scale'):
                rec=one(batch[f'fourth/{test}/levels-{c}-1.log'])
                assert rec['trials']==3
                seq.append(dict(node=node,case=c,seq=test,max_rel2=rec['rel2'],max_eta=rec['eta'],checks=rec['checks']))
    write('levels_runs.csv',allrows);write('levels_sequence.csv',seq)
    output=[]
    for c in cases:
        def agg(field):
            return round(st.mean(st.median(float(r[field]) for r in allrows if r['case']==c and r['node']==node) for node in nodes),6)
        a=by_case[c]
        best=min(float(a['cu08']),float(a['cu10']))
        b=dict(case=c,target=a['target'],v1=a['v1'],v3=a['auto'],v4=agg('resident'),cu08=a['cu08'],cu10=a['cu10'],
               cpu48=a['cpu48'],v4_io=agg('io'),best_cu_io=min(float(a['cu08_io']),float(a['cu10_io'])),
               v4_first=agg('first'),v4_proxy=agg('proxy'),cpu48_proxy=a['cpu48_proxy'],
               cu08_proxy=a['cu08_proxy'],cu10_proxy=a['cu10_proxy'],speedup=round(best/agg('resident'),5),
               proxy_over_target=round(agg('proxy')/float(a['target']),5),v3_back=a['backward'],v4_back=agg('backward'),
               v4_factor=agg('factor_forward'),depth=agg('depth'),launches=agg('launches'))
        output.append(b)
    write('comparison.csv',output)
    print('V4 geo speedup',st.geometric_mean(r['speedup'] for r in output),'wm',st.geometric_mean(r['proxy_over_target'] for r in output))
    print('V4 max rel',max(r['rel2'] for r in allrows),'seq',max(r['max_rel2'] for r in seq),'eta',max(r['max_eta'] for r in seq))
if __name__=='__main__':
    checkdev()
    if Path('g0010-results.tgz').exists():paired()
    if Path('g0010-levels.tgz').exists():v4()
