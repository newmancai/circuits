"""Recompute the separate fixed-K operator benchmark; never used for solver times."""
from report import *
def panels():
    measurements=[]
    for node in nodes:
        with archive(node,'micro') as z:
            for m in z:
                if not m.name.startswith('micro/') or not m.name.endswith('.log') or m.name=='micro/build.log':continue
                c,i=Path(m.name).stem.rsplit('-',1)
                t=load(z,m.name)
                assert c in cases[:5] and i in ['0','1','2']
                assert 'FAIL' not in t and t.strip().splitlines()[-1].startswith('PASS'),m.name
                lib=kv(next(l for l in t.splitlines() if l.startswith('micro library=')))
                results=[kv(s) for s in t.splitlines() if s.startswith('panel_test ')]
                assert [v['q'] for v in results]==list('01234')
                for v in results:
                    assert float(v['error'])<1.e-12 and v['k']=='16'
                    assert 0<int(v['destinations'])<=int(v['m'])*int(v['n'])
                    measurements.append(dict(node=node,case=c,rep=i,**lib,**v))
    assert len(measurements)==150
    save_var('panel_processes.csv',measurements)
    out=[]
    for c in cases[:5]:
        for q in '01234':
            group=[x for x in measurements if x['case']==c and x['q']==q]
            assert len(set((x['node'],x['rep']) for x in group))==6
            row=dict(case=c,q=q)
            for k in ('library','eligible','level','m','n','k','rect','destinations'):
                assert len(set(x[k] for x in group))==1,(c,q,k)
                row[k]=int(group[0][k])
            row['max_error']=max(float(x['error']) for x in group)
            for k in ('native_us','cublas_us','fused_us','separate_us'):
                row[k]=st.mean(med(float(x[k]) for x in group if x['node']==n) for n in nodes)
                for n in nodes:
                    assert all(float(x[k])>0 for x in group if x['node']==n)
                row[k[:-3]+'_gflops']=row['m']*row['n']*32/row[k]/1.e3
            row['dense_speedup']=row['cublas_us']/row['native_us']
            row['fusion_speedup']=row['separate_us']/row['fused_us']
            row['dense_wins']=sum(float(x['cublas_us'])>float(x['native_us']) for x in group)
            row['fusion_wins']=sum(float(x['separate_us'])>float(x['fused_us']) for x in group)
            out.append(row)
    save('panels.csv',out)
    for c in cases[:5]+['all']:
        sel=[x for x in out if x['case']==c or c=='all']
        for k in ['dense_speedup','fusion_speedup']:
            ratios=[x[k] for x in sel]
            print(c,k,sum(r>1 for r in ratios),'/',len(ratios),'geomean',round(st.geometric_mean(ratios),4))
if __name__=='__main__':panels()
