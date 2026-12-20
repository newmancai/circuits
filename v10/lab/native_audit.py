"""Independently check all CLI timestamps, fresh row bindings and native outputs."""
from pathlib import Path as P
import json,sys,tarfile,re,struct,statistics as st,csv,collections as co
sys.path.insert(0,str(P('fieldlab').resolve()))
from audit import check,audit as au
sys.path.insert(0,str(P('front').resolve()))
import plan,expand
def expected(inp):
    a,names,rows,z=expand.read_table(inp)
    a=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
    ops=plan.lower(a,names)
    assert len(rows)==100 and len(ops)==49
    spells=struct.pack('<4i',0x4e535047,100,92,49)
    for name,*v in ops:spells+=struct.pack('<128s5i',name.encode('ascii'),*v)
    for r in rows:spells+=struct.pack('<92d',*map(float,r))
    return expand.instantiate(a,names,rows[0],z,True),spells
def read(host,tag):
    records={}
    with tarfile.open(f'{host}-{tag}.tgz','r|gz')as t:
        for f in t:
            if not f.isfile():continue
            key=f.name.removeprefix(tag+'/')
            if tag=='nprobe'or key.endswith(('timing.csv','events.csv','result.json','input.plan','001.sp','shell.log','process.csv','compiled.sha256')):
                assert key not in records
                records[key]=t.extractfile(f).read()
    return records
def csvbytes(a):return list(csv.DictReader(a.decode().splitlines()))
def main():
    tag='nsteady'
    detail=check(tag,'ng_native')
    master=[];summary=[];derived=[];negative=[];seen={}
    source=expected(P('publicsrc/task2/public100.sp').read_bytes())
    for h in au.nodes:
        data=read(h,tag)
        build={name:sha for sha,name in [ln.split()for ln in data['single_cpu/compiled.sha256'].decode().splitlines()]}
        for k,v in build.items():
            if k.startswith('native/'):assert v==au.digest(P(k)),k
        for item in csvbytes(data['process.csv']):
            assert item['host']==h
            name=item['trial'];n=name+'/'
            method=item['experiment'];q=json.loads(data[n+'result.json'])
            w,=[x for x in detail if x['host']==h and x['trial']==name]
            assert q['cores']==list(range(32,48))and w['experiment']==method
            outer=(int(item['end_ns'])-int(item['start_ns']))*1e-6
            assert outer==float(item['outer_ms'])>float(w['full_ms'])==q['full_ms']==float(item['full_ms'])
            assert w['official']=='100'and (method=='share'or w['native_exact']=='100')
            if method in ('quick','native','checked'):
                assert (data[n+'001.sp'],data[n+'input.plan'])==source
                assert q['plan']==au.sha(source[1])and q['exe_sha']==build['planO/client']
            if method in ('native','checked'):
                times,=csvbytes(data[n+'timing.csv'])
                assert int(times['check'])==(method=='checked') and times['retries']=='0'and times['clones']=='6'and times['cuts']=='48'
                assert int(item['start_ns'])<=int(times['outer_ns'])<=int(times['begin_ns'])<int(times['done_ns'])<=int(item['end_ns'])
                assert (int(times['done_ns'])-int(times['begin_ns']))*1.e-6==q['full_ms']
                rows=csvbytes(data[n+'events.csv'])
                assert len(rows)==len(q['runs'])==100
                for x,y in zip(rows,q['runs']):
                    assert int(x['idx'])==y['idx'] and int(x['points'])==y['points']==y['checked_points']
                    assert float(x['eta'])==y['accepted_eta']<=1.e-10 and int(x['retry'])==0
                    assert int(times['prepared_ns'])<=int(x['start_ns'])<int(x['stop_ns'])<=int(x['export_ns'])<=int(times['done_ns'])
                    if method=='checked':
                        assert y['state_checked']>0 and y['plan_hits']==y['plan_shadow']and y['schedule_solve']==y['schedule_compared']
            assert int(item['block'])==int(name.split('--')[0])//5
            master.append(item)
        test=read(h,'nprobe');results=json.loads(test['tested.json'])
        for q in results['invalid']:
            assert q['code'] and q['error'].startswith('Simulation failed:')
            negative.append(dict(host=h,**q))
        for q in results['success']:
            root=q['kind']+str(q['seed'])+'/'
            data=test[root+'table/public100.sp'];tmp=expected(data)
            assert au.sha(data)==q['input_sha'] and au.sha(tmp[1])==q['plan']
            for prefix in ('parse/','native/'):assert (test[root+prefix+'001.sp'],test[root+prefix+'input.plan'])==tmp
            r=json.loads(test[root+'native/result.json'])
            assert r['cores']==list(range(64,80))and r['host'].split('.')[0]==h and len(r['runs'])==100
            for j,x in enumerate(r['runs'],1):
                leaf=f'test_{j:03d}_tran.out'
                b=test[root+'stock/'+leaf]
                assert b==test[root+'native/'+leaf] and au.sha(b)==seen.setdefault((root,j),au.sha(b))
                assert x['accepted_eta']<=1.e-10 and x['idx']==j and x['points']==x['checked_points']
            derived.append(dict(host=h,mode=q['kind'],seed=q['seed'],exact=100,digest=q['input_sha'],plan=q['plan'],check=q['check']))
    assert len(derived)==16 and len(negative)==12 and len(master)==len(detail)==120
    for name in ['stock','share','quick','native','checked']:
        rows=[x for x in master if x['experiment']==name]
        def slots(k):return {(x['host'],x['block']):float(x['outer_ms'])for x in master if x['experiment']==k}
        base=slots(name);other=slots('native')
        assert len(base)==len(rows)==24 and set(base)==set(other)
        r=dict(experiment=name,n=len(rows),wins=sum(x>other[k]for k,x in base.items()),
          median_save=st.median(x-other[k]for k,x in base.items()),ratio=st.median(x/other[k]for k,x in base.items()))
        for k in ('outer_ms','full_ms','outside_ms'):r[k]=st.median(float(x[k])for x in rows)
        for h in au.nodes:r[h+'_ms']=st.median(float(x['outer_ms'])for x in rows if x['host']==h)
        summary.append(r)
        print(name,*[round(v,4)for v in list(r.values())[1:]])
    for k,v in [('inputs',derived),('rejected',negative),('runs',master),('summary',summary)]:au.out('lab_native_'+k,v)
if __name__=='__main__':main()
