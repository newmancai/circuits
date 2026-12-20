"""Supplemental diagnostics. Simulator never receives waveforms or indexes of
successful cases. Each variant starts every 100-row table, including its
difficult points. The archive is evaluated only off-line against an already
completed strict stress experiment on the same inputs and CPU mask."""
from pathlib import Path as P
import sys,os,socket,json,random,time
import stress as q
def main(out,methods='opDirect,opPeer,opWarmStrict,opWarm',kind='stress'):
    d=P(out);d.mkdir();rng=random.Random(51873+sum(map(ord,socket.gethostname())))
    assert len(os.sched_getaffinity(0))==16
    opts=q.choices();q.u.fast.patch()
    plan=q.samples(kind);names=methods.split(',')
    assert len(names)==len(set(names))
    seq=[]
    for i,(m,seed) in enumerate(plan):
        loc=d/f'{m}{seed}';loc.mkdir();table=loc/'table';inputs=q.variation.derive(table,m,seed)
        names=names.copy();rng.shuffle(names)
        configs={k:opts[k] for k in names}
        (loc/'jobs.json').write_text(json.dumps(dict(configs=configs,inputs=inputs)))
        for k,c in configs.items():
            case=loc/k
            before=time.perf_counter_ns();rc=0
            try:rec=q.u.h.batch(case,n=100,clients=16,root=table,**c)
            except RuntimeError:rc=1
            elapsed=(time.perf_counter_ns()-before)*1.e-6
            event=dict(method=k,kind=m,seed=seed,rc=rc,wrapper_ms=elapsed,outputs=len(list(case.glob('*_tran.out'))))
            if not rc:
                assert all(x['points']==x['checked_points']and x['no_solve']==0 and x['accepted_eta']<=1.e-10 for x in rec['runs'])
                event['measured_ms']=rec['full_ms']
            seq.append(event)
            with (d/'runs.jsonl').open('a')as f:print(json.dumps(event),file=f)
            print('DIAGNOSTIC',i,k,seed,rc,event['outputs'],round(elapsed,3),flush=True)
        print('TABLE_DONE',i,m,seed,flush=True)
    print('TESTS_DONE',len(seq),'incomplete',sum(t['rc']for t in seq),flush=True)
if __name__=='__main__':main(*sys.argv[1:])
