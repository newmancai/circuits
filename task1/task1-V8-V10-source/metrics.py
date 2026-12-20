"""Recreate the scorecard directly from node archives. No GPU or external Python packages needed."""
import csv,gzip,hashlib,math,os,re,statistics as st,tarfile
from pathlib import Path
import sys
os.chdir(Path(__file__).resolve().parent)
nodes=('g0010','g0011')
cases=['ASIC_100k','ASIC_100ks','ASIC_680ks','G2_circuit','twotone']
methods=['v7','v8','v9','v10','cu08','cu10']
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
    if lines[-1]=='PASS':
        seq=[int(l.split()[1]) for l in lines if l.startswith('trial ')]
        assert seq==([0] if 'external_PQ=' in t and len(trials)==1 else list(range(-2,len(trials))))
    vals['trials']=len(trials)
    if lines[-1].startswith('PASS cpu='):
        end=kv(lines[-1]);front=kv(next(l for l in lines if l.startswith('ck ')))
        vals.update(first=float(end['first']),threads=int(end['threads']),lu=int(front['slots']),
                    analyze=float(front['analyze']),factor=float(front['factor']))
        vals['io']=st.median(float(kv(l)['total']) for l in trials)
        assert abs(vals['io']-float(end['total']))<2.e-6
        for k in ('rf','tri'):vals[k]=st.median(float(kv(l)[k]) for l in trials)
        assert len(checks)==len(trials)+3
    elif lines[-1]=='PASS':
        first=next(l.split() for l in lines if l.startswith('first '))
        vals.update(first=float(first[-1]),analyze=float(first[2]),factor=float(first[3]))
        vals.update(io=st.median(float(l.split()[-1]) for l in trials),resident=st.median(float(l.split()[-2]) for l in trials))
        vals.update(rf=st.median(float(l.split()[2]) for l in trials),tri=st.median(float(l.split()[3]) for l in trials))
        lib=kv(next((l for l in lines if l.startswith('library ')),''))
        if lib.get('rc')=='0':vals['lu']=int(lib['factor_slots'])
        gr=kv(next((l for l in lines if l.startswith('graph ')),''))
        if gr:vals.update(graph=int(gr['enabled']),capture=float(gr['capture_ms']))
        assert len(checks)==1+3*len(seq)
    else:
        end=kv(lines[-1])
        vals['first']=float(end['first'])
        for k in ('io','resident'):
            vals[k]=st.median(float(kv(l)[k]) for l in trials)
            assert abs(vals[k]-float(end[k]))<2.e-6
        for prefix in ['frontend ','probe ','gpu ','shape ','cold ','routing ','layout ','custom ','ordering ','scc ','checked ','reduce ','matching ','certificate ','gpu_stats ','stats ','selection ','quality ']:
            line=next((l for l in lines if l.startswith(prefix)),'')
            for k,v in kv(line).items():
                if k in ('first_ms','name'):continue
                if k in ('policy','method'):
                    vals['route']=v;continue
                if k=='order_ms':
                    vals['ordering']=float(v);continue
                if k=='order' and prefix=='routing ':continue
                vals[k.removesuffix('_ms')]=float(v)
        for k in ('order','threshold','tail'):vals[k]=int(end[k])
        if 'route' not in vals:vals['route']=kv(lines[0]).get('order','')
        if vals['route']=='frozen':vals['route']+=str(vals['order'])
        assert len(checks)==2+2*(len(trials)+2)
    assert len(trials)>=1 and all(math.isfinite(vals[v]) and vals[v]>0 for v in ('io','first'))
    if 'resident' in vals:assert math.isfinite(vals['resident']) and vals['resident']>0
    vals['proxy']=vals['io']+.005*vals['first']
    if lines[-1]!='PASS':assert abs(vals['proxy']-float(end['proxy']))<2e-6
    return vals
def save_var(path,records):
    keys=dict.fromkeys(k for r in records for k in r)
    save(path,[{k:r.get(k,'') for k in keys} for r in records])
def med(x):return st.median(x)
