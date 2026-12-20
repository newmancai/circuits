import io,csv,tarfile,sys,re,statistics as st
from pathlib import Path
from collections import defaultdict
root=Path(__file__).parent
tag=sys.argv[1] if len(sys.argv)>1 else 'final'
def write(f,rows):
    with (root/f).open('w',encoding='utf-8-sig',newline='') as g:
        w=csv.DictWriter(g,list(dict.fromkeys(k for row in rows for k in row)))
        w.writeheader();w.writerows(rows)
trials=[];runs=[];groups=defaultdict(list);group_trials=defaultdict(list)
phases=['setup_ms','analysis_ms','factor_ms','solve_first_ms','first_wall_ms']
cols=['refactor_ms','solve_ms','resident_ms','transfer_ms']
with tarfile.open(root/(tag+'.tgz')) as archive:
    for node in ['g0010','g0011']:
        with tarfile.open(fileobj=io.BytesIO(archive.extractfile(node+'-'+tag+'.tgz').read())) as tf:
            for k in sorted(tf.getnames()):
                if not k.endswith('.log'):continue
                v,n,zeros,alg,i=Path(k).stem.split('-')
                key=(node,n,v,zeros,alg)
                raw=tf.extractfile(k).read().decode(errors='replace')
                lines=raw.splitlines()
                info=dict(node=node,case=n,version={'08':'0.8.0.10','10':'1.0.0.35'}[v],zeros=zeros,config=alg)
                rec=dict(**info,process=int(i),status='FAIL',detail=lines[-1] if lines else 'no output')
                meta=re.search(r'n=(\d+) csr=(\d+) zeros=(\d+) sym=(\d+)',raw)
                if meta:rec.update(zip(['n','csr_nnz','explicit_zeros','symmetric_input'],map(int,meta.groups())))
                first=next((l for l in lines if l.startswith('first ')),None)
                if first:rec.update(zip(phases,map(float,first.split()[1:])))
                for metric in ('eta','rel2','component'):
                    measurements=re.findall(r'\b'+metric+r'=([0-9.eE+-]+)',raw)
                    if measurements:rec['max_'+metric]=max(map(float,measurements))
                samples=[l.split() for l in lines if l.startswith('trial ') and int(l.split()[1])>=0]
                if lines and lines[-1]=='PASS':
                    assert len(samples)==7 and rec['max_rel2']<=1e-6 and rec['max_eta']<=1e-10
                    assert raw.count('eta=')==28 and 'NVIDIA H200' in raw
                    assert 'header='+('800' if v=='08' else '10000') in raw
                    rec.update(status='PASS',detail='')
                    for t in samples:
                        row=dict(**info,process=int(i),repeat=int(t[1]))
                        row.update(zip(cols,map(float,t[2:])))
                        group_trials[key].append(row);trials.append(row)
                groups[key].append(rec);runs.append(rec)
write('processes.csv',runs);write('trials.csv',trials)
summary=[]
for key,all_runs in groups.items():
    rs=[r for r in all_runs if r['status']=='PASS'];ts=group_trials[key]
    s={k:all_runs[0][k] for k in ['node','case','version','zeros','config']}
    s.update(passed=len(rs),processes=len(all_runs),repeats=len(ts))
    if len(rs)==len(all_runs):
        s.update({k:st.median(r[k] for r in rs) for k in phases})
        s.update({k:st.median(t[k] for t in ts) for k in cols})
        s.update({k:max(r[k] for r in rs) for k in ['max_rel2','max_eta']})
        s.update(low_ms=min(t['resident_ms'] for t in ts),high_ms=max(t['resident_ms'] for t in ts))
    summary.append(s)
write('summary.csv',summary)
comp=[]
for p in csv.DictReader((root/'ppt.csv').open(encoding='utf-8-sig')):
    n=p['matrix'];row=dict(matrix=n,ppt_weighted_ms_est=round(float(p['team_weighted_ms_est']),4))
    for v,alg in [('0.8.0.10','default'),('0.8.0.10','match'),('0.8.0.10','eps'),('0.8.0.10','matchir'),('1.0.0.35','default')]:
        items=[s for s in summary if s['case']==n and s['version']==v and s['zeros']=='keep' and s['config']==alg]
        for k in ['resident_ms','transfer_ms']:
            label=v+'_'+alg+'_'+k
            if not items:row[label]='-'
            elif len(items)==2 and all(k in s for s in items):row[label]=round(st.mean(s[k] for s in items),5)
            else:row[label]='FAIL'
    comp.append(row)
write('comparison.csv',comp)
for row in comp:print(' '.join(str(v) for v in row.values()))
print('processes',len(runs),'trials passed',len(trials))
