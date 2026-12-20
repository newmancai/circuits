"""Paired clock and strict correctness test. All data are checked after timing.
The stock binary is the unmodified NGSPICE 47 KLU build. Its Python harness,
and the native controller for each candidate, export identical text waveforms."""
from hybrid import *
def main(tag,cuda,path,arms,reps='10',root='publicsrc/task2'):
    assert len(os.sched_getaffinity(0))==16
    p=P(path);p.mkdir()
    n=int(reps);seq=arms.split(',')
    assert seq[0]=='stock'and 1<=n<=24
    info=dict(node=socket.gethostname(),tag=tag,cuda=cuda,cores=sorted(os.sched_getaffinity(0)),arms=seq,
       reps=n,netlist=sha((P(root)/'public100.sp').read_bytes()),
       sim=sha((P(tag)/'simulate').read_bytes()),client=sha((P(tag)/'client').read_bytes()),
       gpu=sha((P(cuda)/'resident').read_bytes()),stock=sha(P('fork47/orig').read_bytes()))
    (p/'config.json').write_text(json.dumps(info,indent=2))
    rng=random.Random(232710+sum(map(ord,info['node'])))
    server=Service(str(P(cuda)/'resident'),1,p/'service.log')
    rows=[];cache={}
    try:
        for rep in range(-1,n):
            for arm in (seq if rep<0 else rng.sample(seq,len(seq))):
                tmp=path+'_t';d=p/f'b{len(rows):03d}'
                accel=int(options(arm).get('NS_GPU','0'))
                extra=server.env() if accel else None
                elapsed,t=launch(tag,arm,tmp,root,extra_env=extra)
                P(tmp).rename(d)
                if arm=='stock':
                    assert t['clients']==16 and t['n']==100 and t['exe_sha']==info['stock']
                    proof=[]
                    for i in range(1,101):
                        k=f'test_{i:03d}'
                        data=(d/(k+'_tran.out')).read_bytes()
                        w,h,count=waves.export((d/(k+'.raw')).read_bytes())
                        assert data==w==(p/'b000'/(k+'_tran.out')).read_bytes()
                        proof.append(dict(case=i,sha=sha(data),points=count))
                    save(d/'cases.csv',proof)
                    record=dict(full_ms=t['full_ms'],outer_ms=elapsed,exact=len(proof),both=len(proof),
                        points=sum(r['points']for r in proof),signature=sha(''.join(r['sha']for r in proof).encode()))
                else:
                    record=collect(d,p/'b000',arm,rep,t,elapsed,cache,True)
                    record.update(metrics(d,1 if accel else 0))
                    assert record['points']==rows[0]['points'] and record['signature']==rows[0]['signature']
                    assert record['exact']==100
                record.update(trial=rep,arm=arm,batch=d.name,prep_ms=t['prep_ms'])
                rows.append(record)
                keys=sorted(set().union(*(r.keys()for r in rows)))
                save(p/'runs.csv',[{k:r.get(k,'')for k in keys}for r in rows])
                print(rep,arm,round(record['full_ms'],2),round(elapsed,2),record['exact'],record.get('gpu',0),flush=True)
    finally:server.close()
if __name__=='__main__':main(*sys.argv[1:])
