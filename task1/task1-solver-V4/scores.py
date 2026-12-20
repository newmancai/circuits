"""Recompute process-paired weighted proxies from archived trials. No mixing different machines."""
import csv, statistics as st
from pathlib import Path
root=Path(__file__).resolve().parent
def read(file):
    with open(file,encoding="utf-8-sig") as f: return list(csv.DictReader(f))
def write(file,rows):
    with open(file,"w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader();w.writerows(rows)
def targets():
    return {r['matrix']:round(float(r['team_weighted_ms_est']),3) for r in read(root/'targets.csv')}
def archive():
    base=root.parent/'task1'
    processes=read(base/'processes.csv')
    trials=read(base/'trials.csv')
    key=lambda r:tuple(r[x] for x in ('node','case','version','zeros','config','process'))
    groups={}
    for r in trials:groups.setdefault(key(r),[]).append(r)
    out=[]
    for p in processes:
        if p['zeros']!='keep' or (p['version'],p['config']) not in {('0.8.0.10','match'),('1.0.0.35','default')}:continue
        g=groups[key(p)]
        assert p['status']=='PASS' and len(g)==7 and len(set(r['repeat'] for r in g))==7
        first=float(p['first_wall_ms'])
        io=st.median(float(r['transfer_ms']) for r in g)
        keep=st.median(float(r['resident_ms']) for r in g)
        out.append(dict(zip(('node','case','version','zeros','config','process'),key(p)),first=first,io=io,resident=keep,proxy=first*.005+io))
    assert len(out)==120
    write(root/'paired_scores.csv',out)
    report=[]
    for case,target in targets().items():
        row=dict(case=case,EDA_weighted_ms=target,EDA_iter_ms=6.375 if case=='ASIC_680ks' else '')
        for version,tag in [('0.8.0.10','08'),('1.0.0.35','10')]:
            for field in ('first','io','resident','proxy'):
                med=[]
                for node in ('g0010','g0011'):
                    vals=[r[field] for r in out if r['node']==node and r['case']==case and r['version']==version]
                    if vals:
                        assert len(vals)==3
                        med.append(st.median(vals))
                assert len(med)==(0 if case.startswith('电网') else 2)
                row[tag+'_'+field+'_ms']=round(st.mean(med),6) if med else ''
        report.append(row)
    write(root/'baseline.csv',report)
    for r in report:print(r['case'],r['EDA_weighted_ms'],r['08_proxy_ms'],r['10_proxy_ms'])
if __name__=='__main__':archive()
