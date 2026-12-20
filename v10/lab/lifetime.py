"""Amortization model, not measured multi-RHS workloads.
Each point uses the median of per-process (first + k * hot) before selection.
Conservative crossing checks every integer up to a provable separation bound.
"""
from pathlib import Path as P
import collections as co,math,csv,statistics as st
from clean import out
def read(name):return list(csv.DictReader(P('proof',name+'.csv').open(encoding='utf8')))
def main():
    raw=co.defaultdict(list);events=[]
    def add(r,family,method,first,hot,valid):
        if valid:
            assert float(r['eta'])<=1.e-10 and float(r['rel2'])<=1.e-6
            f=float(first);v=float(hot)
            assert f>0 and v>0
            raw[r['case'],family,method].append((f,v))
            events.append(dict(case=r['case'],family=family,method=method,host=r['host'],first=f,hot=v))
    for q in read('release_process'):
        if q['tag']!='release9'or q['method']=='cli':continue
        add(q,'ours'if q['method']=='lu'else 'dss',q['method']+'@'+q['cards'],q['first'],q['io'],q['valid']=='1')
    for q in read('public_process'):
        if q['tag']=='pubcpu':add(q,'cpu',q['method'],q['first'],q['io'],q['valid']=='1')
    for q in read('cpu_more_runs'):
        add(q,'cpu',q['solver']+'_'+q['threads'],q['first_ms'],q['io'],q['ok']=='1')
    assert all(1<=len(t)<=6 for t in raw.values())
    groups={k:t for k,t in raw.items()if len(t)==6}
    out('lab_cost_samples',[q for q in events if (q['case'],q['family'],q['method'])in groups])
    def median(v,k):return st.median(f+k*g for f,g in v)if k is not None else st.median(g for f,g in v)
    table=[];summary=[]
    refs={r['case']:r for r in read('cpu_more_public')}
    for q in read('release9'):
        c=q['case'];current=refs[c]
        costs={m:{j:t for (i,f,j),t in groups.items()if i==c and f==m}for m in ['cpu','ours','dss']}
        single=costs['ours']['lu@1']
        best=lambda m,k:min((median(t,k),j)for j,t in costs[m].items())
        hot=median(single,None)
        cpu=best('cpu',None)[0]
        assert abs(cpu-float(current['best_io']))<1e-7 and abs(hot-float(q['lu1_io']))<1e-7
        assert abs(best('dss',None)[0]-float(q['dss_best_io']))<1e-7
        assert hot<cpu
        # For every larger k, median(first_gpu + k*hot_gpu) <= max(first_gpu) + k*median(hot_gpu)
        # < k*median(hot_cpu) <= median(first_cpu + k*hot_cpu), for any CPU choice.
        stop=math.floor(max(v[0]for v in single)/(cpu-hot))+1
        lastfail=lastset=-1
        for k in range(stop+1):
            threshold=best('cpu',k)[0]
            if median(single,k)>=threshold:
                lastfail=k
                if best('ours',k)[0]>=threshold:lastset=k
        summary.append(dict(case=c,single_from=lastfail+1,any_card_from=lastset+1,checked_to=stop,hot=hot,hot_cpu=cpu))
        for k in (0,1,5,10,20,50,100,200,500,1000,5000,20000):
            item=dict(case=c,repeats=k,single=median(single,k))
            for m in costs:item[m],item[m+'_method']=best(m,k)
            if k==200:
                assert abs(item['cpu']/200-float(current['best_proxy']))<1e-6
                assert abs(item['single']/200-float(q['lu1_proxy']))<1e-6
            table.append(item)
        print(c,'single/any from',lastfail+1,lastset+1,'bound',stop)
    out('lab_cost_points',table);out('lab_cost_crossings',summary)
if __name__=='__main__':main()
