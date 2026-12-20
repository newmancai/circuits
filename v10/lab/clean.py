"""Check that first-input profiles and a clean rebuild match the published kit."""
import json,csv,sys,hashlib,re,statistics as st,tarfile
from pathlib import Path as P
def out(name,rows):
    with P('proof',name+'.csv').open('w',newline='',encoding='utf8')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def check():
    summary=[];code=[];voltage={}
    for host in ('g0010','g0011'):
        with tarfile.open(host+'-cleanfirst.tgz')as t:
            def read(n):return t.extractfile(n).read()
            def doc(n):return json.loads(read(n))
            baseline={P(n).name:read(n)for n in t.getnames()if '--stock/'in n}
            assert len(baseline)==100
            for k,v in baseline.items():assert voltage.setdefault(k,v)==v
            built=int(re.search(rb'READY build ms=(\d+)',read('newbuild.out'))[1])
            lab=int(re.search(rb'READY research ms=(\d+)',read('newlab.out'))[1])
            for file,words in [('pilot100','PLAN_TESTED'),('modelPilot','FINISHED'),('trafficPilot','TRAFFIC_OK'),('arrivalPilot','RELEASE_OK'),('latencyPilot','TRAFFIC_OK'),('fsanity','mismatches 0')]:
                assert words.encode() in read(file+'.out')
            for name in ('vdirect_obj','vexp_obj'):assert b'MATH_CHECK values=12582912 bad=0'in read(name+'/check.log')
            for name,folder in [('calibration.json','fieldlab'),('templates.json','planlab'),('classes.json','polar')]:
                assert doc('cleanrow/'+name)==json.loads(P(folder,name).read_bytes())
            regs=doc('cleanrow/derivation.json')
            assert regs['calls']==1266 and regs['rows_simulated']==1 and regs['layouts']==1
            for label in ('clean1','cleancheck'):
                for k,v in voltage.items():assert v==read(label+'/'+k)
                r=doc(label+'/result.json')
                assert len(r['runs'])==100 and r['host'].split('.')[0]==host and r['cores']==list(range(64,80))
                assert r['exe_sha']==next(x.split()[0]for x in read('planO/client.sha256').decode().splitlines()if x.endswith('  planO/client'))
                def n(k):return sum(int(x.get(k,0))for x in r['runs'])
                assert n('points')==n('checked_points')==14050 and n('retried')==0
                assert n('share_clone')==6 and n('schedule_cuts')==48
                if label=='cleancheck':
                    assert n('state_checked')>0 and n('schedule_compared')==n('schedule_solve')
                summary.append(dict(host=host,test=label,build_ms=built,lab_additional_ms=lab,full_ms=r['full_ms'],
                  eta=max(x['accepted_eta']for x in r['runs']),exact=100,hash=r['exe_sha'],**regs))
        with tarfile.open(host+'-jpilot.tgz')as z:
            for q in csv.DictReader(z.extractfile('packet_code.csv').read().decode().splitlines()):
                code.append(dict(host=host,**q))
    assert len(code)==8 and len(summary)==4
    out('lab_clean',summary);out('lab_packet',code)
    print(len(summary),'clean simulations checked and',len(code),'static workers')
if __name__=='__main__':check()
