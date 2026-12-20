"""Audit every failed original row separately from the completed batch timings.
The simulator's internal analysis timer and child event spans are different
quantities. Never substitute one for the other or fill a missing row with 0.
"""
from pathlib import Path as P
import collections,csv,re,tarfile,json,statistics as st
def main(tag='pstage'):
    table=list(csv.DictReader(P('proof/plan_'+tag+'_failures.csv').open()))
    output=[]
    for h in ('g0010','g0011'):
        cases={str(x['kind'])+str(x['seed']):x for x in table if x['host']==h}
        log=collections.defaultdict(dict)
        with tarfile.open(f'{h}-{tag}.tgz','r|gz') as t:
            for item in t:
                if not item.name.endswith('.log'):continue
                _,case,rest=item.name.split('/',2)
                if case not in cases:continue
                if '_noscore/' in rest or rest=='stock/test_%03d.log'%int(cases[case]['index']):
                    log[case][rest]=t.extractfile(item).read().decode(errors='replace')
        for case,q in cases.items():
            expected=None
            for k in ['stock']+[k for k in q if q[k]=='failed_as_stock']:
                d=log[case];begin=retry=wall=''
                if k=='stock':
                    txt=d['stock/test_%03d.log'%int(q['index'])]
                    retries=0
                else:
                    p=k+'_noscore/'
                    txt=d[p+'test_001.log']
                    lines=[x for x in d[p+'master.log'].splitlines()if x.startswith('FCASE ')]
                    line,=lines
                    idx,slot,code,retries,t0,t2,t1=map(int,line.split()[1:])
                    assert idx==1 and code==1 and retries==1 and t0<t1<t2 and p+'test_001.failed.log'in d
                    begin=(t1-t0)/1e6;retry=(t2-t1)/1e6;wall=(t2-t0)/1e6
                assert 'run simulation(s) aborted'in txt
                tm,delta,node=re.search(r'Timestep too small; time = ([\de+.-]+), timestep = ([\de+.-]+): ([^\r\n]+)',txt).groups()
                node=node.strip().removeprefix('trouble with node ').strip('"')
                it=int(re.search(r'Total iterations = (\d+)',txt)[1])
                elapsed=float(re.search(r'Total analysis time \(seconds\) = ([\de+.-]+)',txt)[1])
                if expected is None:expected=(tm,delta,node,it)
                assert expected==(tm,delta,node,it)
                output.append(dict(host=h,seed=q['seed'],index=q['index'],method=k,time_us=float(tm)*1e6,
                        delta_s=float(delta),node=node,iterations=it,internal_last_ms=elapsed*1000,
                        event_first_ms=begin,event_retry_ms=retry,event_total_ms=wall,observed_retries=retries))
    assert len(output)==50
    with P('proof/stage_failed_details.csv').open('w',encoding='utf8',newline='')as f:
        w=csv.DictWriter(f,list(output[0]));w.writeheader();w.writerows(output)
    for k in ['stock','tailDC']:
        for case in sorted(set(x['seed']for x in output)):
            a=[x for x in output if x['method']==k and x['seed']==case]
            print(k,case,a[0]['index'],a[0]['iterations'],*[round(st.median(x[i]for x in a),3)for i in (['internal_last_ms']if k=='stock'else ['internal_last_ms','event_first_ms','event_retry_ms','event_total_ms'])])
if __name__=='__main__':main()
