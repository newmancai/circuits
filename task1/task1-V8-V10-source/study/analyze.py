import sys
from pathlib import Path as P
sys.path.insert(0,str(P(__file__).resolve().parent.parent))
from extended import *
def screen():
    data=[]
    for n in nodes:
        with archive(n,'screen') as z:
            assert 'FINISHED' in load(z,'screen.out')
            assert digest(extract(z,'study/screen.sh'))==digest(P('study/screen.sh').read_bytes())
            for f in z:
                if '--' not in f.name or not f.name.endswith('.log'):continue
                c,v=P(f.name).stem.split('--')
                q=info(load(z,f.name))
                if q['status']=='pass':assert q['trials']==5
                data.append(dict(node=n,case=c,variant=v,**q))
    assert len(data)==230 and set(Counter((r['case'],r['variant']) for r in data).values())=={2}
    agg=aggregate_rows(data,['case','variant'])
    save_var('screen.csv',agg);save_var('screen_trials.csv',data)
    for c in sorted({r['case'] for r in agg}):
        sel=sorted([r for r in agg if r['case']==c and r['valid']],key=lambda x:x['io'])
        print(c,[(r['variant'],round(r['io'],3),int(r['levels']),int(r['lu'])) for r in sel[:4]])
if __name__=='__main__':screen()
