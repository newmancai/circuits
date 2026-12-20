"""Read the original 100-row inputs and paired voltages from both archives.
Never score absent outputs or include incomplete tables in throughput."""
import csv,json,statistics as st,tarfile,sys,collections as co
from pathlib import Path as P
import numpy as np
sys.path[:0]=[str(P('evidence').resolve())]
import task2 as audit
def data(host,tag,ref=False):
    group=co.defaultdict(dict)
    with tarfile.open(f'{host}-{tag}.tgz','r|gz') as t:
        for e in t:
            if not e.isfile():continue
            parts=e.name.split('/',2)
            if len(parts)<3:
                if e.name==tag+'/runs.jsonl':group['']['trials']=list(map(json.loads,t.extractfile(e).read().splitlines()))
                continue
            _,table,key=parts
            if ref and not key.startswith('stock/') and not key.startswith('table/'):continue
            if key.endswith(('_tran.out','result.json','jobs.json','sweep.csv','public100.sp')):
                assert key not in group[table]
                group[table][key]=t.extractfile(e).read()
    return group
def main(tag='qtrial',reference='pstencil'):
    manifest=[];ledger=[];wrong=[];detail=[];summary=[];cache={}
    for h in ('g0010','g0011'):
        for name in (tag,reference):
            path=P(f'{h}-{name}.tgz')
            manifest.append(dict(host=h,tag=name,sha256=audit.digest(path),bytes=path.stat().st_size))
        ref=data(h,reference,True);test=data(h,tag)
        events=test.pop('')['trials']
        assert set(ref)==set(test)
        completed=set()
        for event in events:
            table=event['kind']+str(event['seed']);key=event['method'];d=test[table];b=ref[table]
            assert (table,key)not in completed;completed.add((table,key))
            assert d['table/public100.sp']==b['table/public100.sp'] and d['table/sweep.csv']==b['table/sweep.csv']
            assert audit.sha(d['table/public100.sp'])==json.loads(d['jobs.json'])['inputs']['input_sha']
            valid=key+'/result.json'in d
            assert valid==(event['rc']==0)
            eligible='stock/result.json'in b and valid
            info=json.loads(d[key+'/result.json'])if valid else {}
            rows=info.get('runs',[])
            if valid:
                assert info['full_ms']==event['measured_ms'] and len(rows)==100
                assert info['cores']==list(range(64,80)) and info['extra']==json.loads(d['jobs.json'])['configs'][key]['extra']
                assert info['host'].split('.')[0]==h
                for ii,x in enumerate(rows,1):
                    assert x['idx']==ii and x['accepted_eta']<=1.e-10 and x['no_solve']==0 and x['points']==x['checked_points']
            group=dict(host=h,tag=tag,kind=event['kind'],seed=event['seed'],method=key)
            out=[]
            for i in range(1,101):
                name=audit.rkey(i);a0=b.get('stock/'+name);a1=d.get(key+'/'+name)
                if a0 is None or a1 is None:
                    why=('no_reference' if a1 else 'missing' if a0 else 'neither')
                    wrong.append(dict(**group,idx=i,status=why))
                    continue
                k=audit.sha(a0),audit.sha(a1)
                if k not in cache:
                    if a0==a1:cache[k]=(0.,1.,0.,0.,1.)
                    else:cache[k]=audit.measures(np.array(audit.text(a0)),np.array(audit.text(a1)))
                m,c,p,u,v=cache[k]
                ok=int(m<.001 and c>.9);uni=int(u<.001 and v>.9)
                rec=dict(**group,idx=i,status='paired'if ok and uni else 'mismatch',ref=k[0],wave=k[1],exact=int(a0==a1),
                   native=ok,uniform=uni,mae_mV=m*1000,peak_mV=p*1000,uniform_mV=u*1000,corr=c,uniform_corr=v)
                if not(ok and uni):wrong.append(rec)
                out.append(rec)
            assert not eligible or len(out)==100
            def total(k):return sum(int(t.get(k,0))for t in rows) if valid else ''
            ledger.append(dict(**group,complete=int(eligible),candidate_ok=int(valid),reference_ok=int('stock/result.json'in b),
                full_ms=info['full_ms'] if eligible else '',wrapper_ms=event['wrapper_ms'],n=len(out),exact=sum(x['exact']for x in out),
                native=sum(x['native']for x in out),uniform=sum(x['uniform']for x in out),both=sum(x['native']*x['uniform']for x in out),
                retries=total('retried'),max_mae=max((x['mae_mV']for x in out),default=''),max_uniform=max((x['uniform_mV']for x in out),default=''),
                branches=total('branch_skips'),peer=total('branch_shared')))
            detail.extend(out)
        print(h,len(events),'batches',len(cache),'wave pairs',flush=True)
        del test,ref
    for h in ('g0010','g0011'):
        for key in sorted(set(q['method']for q in ledger)):
            rows=[x for x in ledger if x['method']==key and x['host']==h]
            good=[x for x in rows if x['complete']]
            a=dict(tag=tag,host=h,method=key,tables=len(rows),timed=len(good),incomplete=sum(1-x['candidate_ok']for x in rows),full_ms=st.median(x['full_ms']for x in good)if good else '')
            for k in ('n','exact','native','uniform','both'):a[k]=sum(x[k]for x in rows)
            for k in ('max_mae','max_uniform'):a[k]=max(x[k]for x in rows if x[k]!='')
            a['retries_per_timed']=st.median(x['retries']for x in good) if good else ''
            summary.append(a)
            print(h,key,*[round(a[k],3)if a[k]!=''else '-'for k in ('full_ms','n','exact','both','max_mae','max_uniform','incomplete')])
    for k,a in [('summary',summary),('runs',ledger),('misses',wrong),('archives',manifest)]:
        audit.out('quality_'+tag+'_'+k,a)
if __name__=='__main__':main(*sys.argv[1:])
