"""CPU and previous cuDSS measurements. Run in the directory with the two raw log archives."""
import csv,io,json,math,re,statistics as st,tarfile
from pathlib import Path
from collections import defaultdict
nodes=['g0010','g0011']
cases='ASIC_100k G2_circuit ASIC_680ks twotone ASIC_100ks add32 rajat13 rajat27 bcircuit rajat26'.split()
def read(f):
    with open(f,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def write(file,rows):
    with open(file,'w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader();w.writerows(rows)
gpu=read('gpu.csv')
def gpuval(node,n,v='0.8.0.10',kind='resident_ms'):
    alg='match' if v=='0.8.0.10' else 'default'
    row,=[r for r in gpu if (r['node'],r['case'],r['version'],r['zeros'],r['config'])==(node,n,v,'keep',alg)]
    assert row['repeats']=='21' and row['passed']=='3'
    return float(row[kind])
lat=defaultdict(list);records=[];skipped=[];tp=[];tests=[]
for node in nodes:
    with tarfile.open(node+'.tgz') as tf:
        def text(path):return tf.extractfile(path).read().decode(errors='replace')
        for path in sorted(tf.getnames()):
            if not re.fullmatch(r'(lat|clean|socket)/[^/]+\.txt',path):continue
            name=Path(path).stem
            solver,th,n,idx=name.split('-')
            algo=solver+th
            r=dict(node=node,case=n,backend=solver,threads=int(th),process=int(idx))
            s=text(path)
            times=[float(v) for v in re.findall(r'^trial \d+ ([\d.]+)$',s,re.M)]
            if not s.rstrip().endswith('PASS') or len(times)!=7:
                skipped.append(dict(**r,tail=' | '.join(s.splitlines()[-3:])));continue
            errors=[list(map(float,p)) for p in re.findall(r'eta=(\S+) rel2=(\S+) component=(\S+)',s)]
            assert len(errors)==10 and max(e[0] for e in errors)<=1e-10 and max(e[1] for e in errors)<=1e-6
            assert n+'.mtx' in s and 'mode=keep' in s and min(times)>0
            tests.append(dict(**r,max_eta=max(e[0] for e in errors),max_rel2=max(e[1] for e in errors),median_ms=st.median(times)))
            lat[node,n,algo]+=times
            for k,v in enumerate(times):records.append(dict(**r,trial=k,ms=v))
        for n in cases:
            fn='parallel/'+n+'.jsonl'
            if fn not in tf.getnames() or fn+' PASS' not in text('wide.log'):continue
            rows=[json.loads(l) for l in text(fn).splitlines()]
            assert len(rows)==5 and all(r['max_rel2']<=1e-6 and r['workers']==8 and len(r['bounds'])==8 for r in rows)
            tp.append(dict(node=node,case=n,workers=8,systems_s=st.median(r['systems_s'] for r in rows),amortized_ms=st.median(r['ms_per_system'] for r in rows),max_start_skew_ms=max(r['start_skew_ms'] for r in rows)))
write('latency.csv',records);write('processes.csv',tests);write('concurrency.csv',tp)
if skipped:write('incomplete.csv',skipped)
print('passed processes',len(tests),'incomplete',len(skipped),'concurrent groups',len(tp))
print('incomplete',[(r['case'],r['backend']) for r in skipped][:8])
by_node=[];both=[]
cpu=['klu1','ckt1','fused1','ckt8','fused8','ckt16','ckt32','fused32','pardiso1','pardiso8','pardiso32','mumps1']
if any(k[2]=='ckt48' for k in lat):cpu+=['ckt48']
for n in cases:
    pair=[]
    for node in nodes:
        d={k:st.median(lat[node,n,k]) for k in cpu if len(lat[node,n,k])==21}
        d['cuDSS08']=gpuval(node,n);d['cuDSS08_IO']=gpuval(node,n,kind='transfer_ms')
        d['cuDSS10']=gpuval(node,n,'1.0.0.35')
        y=[r for r in tp if r['node']==node and r['case']==n]
        if y:d['ckt_8proc_amortized']=y[0]['amortized_ms']
        pair.append(d);by_node.append(dict(node=node,case=n,**d))
    d={k:st.mean(x[k] for x in pair) for k in pair[0] if k in pair[1]}
    conf=[k for k in cpu if k in d]
    if not conf:continue
    key=min(conf,key=d.get)
    rec=dict(case=n,fastest_tested=key,cpu_ms=d[key],gpu08_ms=d['cuDSS08'],cpu_over_gpu=d[key]/d['cuDSS08'],**d)
    both.append(rec)
    print(n,key,' '.join('%s=%.4f'%(k,d[k]) for k in conf+['cuDSS08']))
write('by_node.csv',by_node);write('comparison.csv',both)
for k in ['cpu_ms','ckt1','ckt8','ckt16','ckt32','ckt48','cuDSS08','cuDSS08_IO','cuDSS10','ckt_8proc_amortized']:
    if len(both)==10 and all(k in r for r in both):
        print(k,'geomean_ms',st.geometric_mean(r[k] for r in both),'sum_ms',sum(r[k] for r in both),'cpu/gpu',st.geometric_mean(r[k]/r['gpu08_ms'] for r in both),'gpu_wins',sum(r[k]>r['gpu08_ms'] for r in both))
