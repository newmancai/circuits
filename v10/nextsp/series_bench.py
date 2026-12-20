"""Paired repeated-submission experiment. Same number and ordering of cases
with and without overlapping CUDA service startup. Verification outside timing."""
from series import *
from measure import launch,collect
from hybrid import metrics
import random
def bench(tag,cuda,folder,cards,reps,sizes='1,4,16',arms='v2,gpu,overlap',mode='all'):
    cards=int(cards);reps=int(reps);numbers=list(map(int,sizes.split(',')))
    assert 1<=reps<=30 and all(0<n<=256 for n in numbers)
    d=P(folder);d.mkdir()
    root='publicsrc/task2'
    launch(tag,'stock',folder+'_s',root)
    P(folder+'_s').rename(d/'stock')
    control=d/'stock'
    order=random.Random(1284018+sum(map(ord,socket.gethostname())))
    runs=[];batches=[]
    for j in range(reps):
        choices=[(n,a)for n in numbers for a in arms.split(',')if not (n==1 and a=='overlap')]
        order.shuffle(choices)
        for n,a in choices:
            events=[0.]*n
            if mode=='arrival':
                for k in range(1,n):events[k]=events[k-1]+[80.,250.,170.,340.,100.,100.][(k-1)%6]
            else:assert mode=='all'
            tmp=folder+'_u';dst=d/f'run{len(runs):03d}'
            s,rs=run(tag,cuda,tmp,a,cards,*([root]*n),arrival=events,arm=os.getenv('NX_ARM',DEFAULT))
            P(tmp).rename(dst)
            s.update(rep=j,dir=dst.name,arrival=mode)
            for q in rs:
                out=dst/f"b{q['batch']:04d}"
                t,=load(out/'timing.csv')
                row=collect(out,control,q['backend'],j,t,q['service_ms'],{},True)
                assert row['exact']==100 and row['both']==100
                job=metrics(out,q['devices'])
                q.update(exact=row['exact'],signature=row['signature'],dc=row['dc'],tran=row['tran'],
                         gpu=job['gpu'],rollback=job['rollback'],move=job['move'],sent=job['sent'],
                         elapsed=job['elapsed'],bytes=job['bytes'],devices_used=job['cards_used'],
                         rep=j,dir=dst.name,n=n)
                batches.append(q)
            runs.append(s)
            save(d/'runs.csv',runs);save(d/'batches.csv',batches)
    print('SERIES_COMPLETE',len(runs),len(batches))
if __name__=='__main__':bench(*sys.argv[1:])
