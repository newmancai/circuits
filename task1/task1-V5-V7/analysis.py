"""Recreate the scorecard directly from node archives. No GPU or external Python packages needed."""
import csv,gzip,hashlib,math,os,re,statistics as st,tarfile
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
nodes=('g0010','g0011')
cases=['ASIC_100k','ASIC_100ks','ASIC_680ks','G2_circuit','twotone']
methods=['v5','v6','v7','reuse','cu08','cu10']
def save(fn,rows):
    with open(fn,'w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
def rows(fn):
    with open(fn,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def load(z,path):
    return z.extractfile(path).read().decode('utf8',errors='replace')
def kv(t):
    return dict(re.findall(r'(\w+)=([^\s]+)',t))
def parse(t):
    lines=t.strip().splitlines()
    assert lines[-1].startswith('PASS') and 'FAIL' not in t,lines[-1]
    checks=[kv(l) for l in lines if l.startswith('eta=')]
    assert checks
    vals={}
    for key in ('eta','rel2','component'):
        data=[float(k[key]) for k in checks]
        assert all(map(math.isfinite,data))
        vals[key]=max(data)
    assert vals['eta']<=1.e-10 and vals['rel2']<=1.e-6
    vals['checks']=len(checks)
    trials=[l for l in lines if l.startswith('trial ') and int(l.split()[1])>=0]
    assert [int(l.split()[1]) for l in trials]==list(range(len(trials)))
    vals['trials']=len(trials)
    if lines[-1]=='PASS':
        first=next(l.split() for l in lines if l.startswith('first '))
        vals.update(first=float(first[-1]),analyze=float(first[2]),factor=float(first[3]))
        vals.update(io=st.median(float(l.split()[-1]) for l in trials),resident=st.median(float(l.split()[-2]) for l in trials))
        assert len(checks)==1+3*(len(trials)+2)
    else:
        end=kv(lines[-1])
        vals['first']=float(end['first'])
        for k in ('io','resident'):
            vals[k]=st.median(float(kv(l)[k]) for l in trials)
            assert abs(vals[k]-float(end[k]))<2.e-6
        for prefix in ['frontend ','probe ','gpu ','shape ','cold ','routing ']:
            line=next((l for l in lines if l.startswith(prefix)),'')
            for k,v in kv(line).items():
                if k in ('first_ms','policy','name'):continue
                vals[k.removesuffix('_ms')]=float(v)
        for k in ('order','threshold','tail'):vals[k]=int(end[k])
        assert len(checks)==2+2*(len(trials)+2)
    vals['proxy']=vals['io']+.005*vals['first']
    if lines[-1]!='PASS':assert abs(vals['proxy']-float(end['proxy']))<2e-6
    return vals
def save_var(path,records):
    keys=dict.fromkeys(k for r in records for k in r)
    save(path,[{k:r.get(k,'') for k in keys} for r in records])
def med(x):return st.median(x)
def process():
    prior={r['case']:r for r in rows('comparison.csv')}
    targets={r['matrix']:round(float(r['team_weighted_ms_est']),3) for r in rows('targets.csv')}
    data=[];changes=[]
    for node in nodes:
        with tarfile.open(f'{node}-freeze.tgz') as z:
            env=load(z,'freeze/env')
            assert node in env and load(z,'freeze/matrices').count(': OK')==10
            for f in ('solver.cu','engine.cuh','planner.h','layout.h','kernels.cuh','input.inc','test.inc','official.sh','reference.cpp','options.inc'):
                assert hashlib.sha256(Path(f).read_bytes()).hexdigest()+'  '+f in env,f
            for case in cases:
                for method in methods:
                    for p in range(1,4):
                        rec=parse(load(z,f'freeze/static-{method}-{case}-{p}.log'))
                        assert rec['trials']==7
                        data.append(dict(node=node,case=case,method=method,process=p,**rec))
                for seq in ('perturb','scaled'):
                    rec=parse(load(z,f'freeze/{seq}-v7-{case}-1.log'))
                    assert rec['trials']==5
                    changes.append(dict(node=node,case=case,sequence=seq,**rec))
    save_var('processes.csv',data);save_var('sequences.csv',changes)
    print('processes, successful checks, max rel2/eta')
    for a in (data,changes):
        print(len(a),sum(x['checks'] for x in a),max(x['rel2'] for x in a),max(x['eta'] for x in a))
    report=[];stages=[]
    for c in cases:
        def select(m,k,node=None):
            return [r[k] for r in data if r['case']==c and r['method']==m and (node is None or r['node']==node)]
        def agg(m,k):
            return round(st.mean(med(select(m,k,node)) for node in nodes),6)
        cu=min(agg('cu08','resident'),agg('cu10','resident'))
        cuio=min(agg('cu08','io'),agg('cu10','io'))
        cold=min(agg('cu08','proxy'),agg('cu10','proxy'))
        a=agg('v7','resident');score=agg('v7','proxy')
        values=select('v7','proxy')
        row=dict(case=c,EDA_est=targets[c],v4=float(prior[c]['v4']),v5=agg('v5','resident'),v6=agg('v6','resident'),
            v7=a,reuse=agg('reuse','resident'),cu08=agg('cu08','resident'),cu10=agg('cu10','resident'),
            cu_over_v7=round(cu/a,5),v4_over_v7=round(float(prior[c]['v4'])/a,4),v7_io=agg('v7','io'),
            best_cu_io=cuio,v7_first=agg('v7','first'),v7_proxy=score,v7_range_lo=min(values),v7_range_hi=max(values),
            under_target=sum(x<targets[c] for x in values),reuse_proxy=agg('reuse','proxy'),cu_proxy=cold,margin_ms=round(targets[c]-score,6))
        report.append(row)
        print(c,*[round(v,4) for v in list(row.values())[1:]])
        for m in ('v5','v6','v7','reuse'):
            stages.append(dict(case=c,method=m,**{k:agg(m,k) for k in ('order','threshold','tail','lu','useful','scalar','padded','targets','max_in','levels','nodes','blocks','bytes','analyze','factor','plan','init','scale','factor_forward','back','first','resident','io','proxy')}))
    save('summary.csv',report);save('stages.csv',stages)
    print('geomean speed vs best GPU',st.geometric_mean(x['cu_over_v7'] for x in report),
        'vs doc',st.geometric_mean(x['EDA_est']/x['v7_proxy'] for x in report))
    for c in cases:
        print(c,'weighted_by_node',[round(med(r['proxy'] for r in data if r['node']==node and r['case']==c and r['method']=='v7'),4) for node in nodes])
    print('max relative error static V7',max(r['rel2'] for r in data if r['method']=='v7'))
def early():
    with tarfile.open('initial.tgz') as z:
        text=load(z,'orders.log').splitlines()
        order=[]
        for a,b,c in zip(text[::3],text[1::3],text[2::3]):
            d=kv(a+' '+b+' '+c)
            d['matrix']=Path(d['matrix']).stem;order.append(d)
        save('order_scan.csv',order)
        with gzip.open(z.extractfile('probe/ASIC_100k.csv.gz'),'rt') as f:
            hot=list(csv.DictReader(f))
        pairs=sum(int(r['pairs']) for r in hot)
        print('v4 hubs work fraction',sum(int(x['pairs']) for x in hot[:2])/pairs,'max other finish us',max(float(r['end_us']) for r in hot[2:]))
        save('hot_rows.csv',hot[:20])
def traces():
    if not Path('g0010-profile.tgz').exists():return
    with tarfile.open('g0010-profile.tgz') as z:
        rows7=[]
        for v in (5,6,7):
            t=load(z,f'trace{v}-kernels.csv')
            lines=t[t.index('Time (%)'):].splitlines()
            for r in csv.DictReader(lines):
                rows7.append(dict(version=v,kernel=r['Name'],pct=r['Time (%)'],count=r['Instances'],total_ms=float(r['Total Time (ns)'])/1e6,avg_us=float(r['Avg (ns)'])/1000))
        save('kernels.csv',rows7)
        audit=[]
        for variant in ('default','original','row_scale','row_back','old_panel','cpu_map','pageable','no_graph'):
            for proc in range(1,4):
                rec=parse(load(z,f'ablate/{variant}-{proc}.log'))
                audit.append(dict(variant=variant,process=proc,**rec))
        save_var('ablation.csv',audit)
        for v in dict.fromkeys(x['variant'] for x in audit):
            print(v,*[round(med(r[k] for r in audit if r['variant']==v),4) for k in ('first','io','resident','proxy','scale','factor_forward','back')])
if __name__=='__main__':
    early();process();traces()
