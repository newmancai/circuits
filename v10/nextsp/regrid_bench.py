"""End-to-end recovery experiment including failed attempts.
The evaluator keeps missing stock rows explicitly unscored. The different
integration grids used by independent controls have separate columns."""
from measure import *
from hybrid import Service
def errpairs(d,base,references):
    events=load(d/'events.csv')
    assert len(events)==100
    out=[]
    for i,e in enumerate(events,1):
        f=f'test_{i:03d}';name=f+'_tran.out'
        raw=(d/(f+'.log')).read_text(errors='replace')
        b=(d/name).read_bytes()
        w,h,n=waves.export((d/(f+'.raw')).read_bytes())
        assert b==w and int(e['idx'])==i and n==int(e['points'])==count(raw,'checked_points') and float(e['eta'])<=1e-10
        interruptions=re.findall(r'^NREGRID .*? work=(\d+)',raw,re.M)
        fail=sum(map(int,interruptions));tries=detail=len(interruptions);bad=0
        for p in d.glob(f+'.*.log'):
            prev=p.read_text(errors='replace')
            # A cold failure prints both NREGRID and the same nwork on exit.
            # The snapshot child uses _exit, so only NREGRID survives.
            fallback=sum(map(int,re.findall(r'^NREGRID .*? work=(\d+)',prev,re.M)))
            fail+=count(prev,'nwork')+(fallback if ('NRESUME 'in prev or 'nwork='not in prev)else 0)
            tries+=1;detail+=int('NREGRID'in prev)
            bad+=int('NREGRID'not in prev)
        rec=dict(idx=i,sha=sha(b),points=n,eta=float(e['eta']),retried=int(e['retry']),
            clone=count(raw,'share_clone'),reported=int(count(raw,'nwork')),lost=fail,failed_attempts=tries,switched=detail,
            restarted=count(raw,'restarted'),resumed=count(raw,'resumed_dc'),cuts=count(raw,'limits'),bad=bad,n=0,exact='',passboth='',stock_mae='',stock_uniform='',peak='')
        q=base/name
        if q.is_file():
            g=q.read_bytes();r=waves.metrics(g,b)if g!=b else None
            rec.update(n=1,exact=int(b==g),passboth=int(r is None or
                (max(r['mae'],r['uniform_mae'])<.001 and min(r['corr'],r['uniform_corr'])>.9)),
                stock_mae=r['mae']if r else 0.,stock_uniform=r['uniform_mae']if r else 0.,peak=r['peak']if r else 0.)
        for k in ['trap5','gear5']:
            for x in ['mae','uniform_mae','corr','uniform_corr','peak']:rec[k+'_'+x]=''
            if i in references:
                q=P(references[i])/k/'wave.out'
                if q.is_file():
                    m=waves.metrics(q.read_bytes(),b)
                    for x in ['mae','uniform_mae','corr','uniform_corr','peak']:rec[k+'_'+x]=m[x]
        out.append(rec)
    save(d/'detail.csv',out)
    return out
def main(tag,top,root,stock,refs,arms,n='0',exe=''):
    n=int(n);d=P(top);d.mkdir();arms=arms.split(',')
    hints={int(x.split('=',1)[0]):x.split('=',1)[1]for x in refs.split(',')if '=' in x}
    server=Service(exe,1,d/'service.log') if exe else None
    rng=random.Random(196125+sum(map(ord,socket.gethostname())));rows=[]
    try:
        for trial in range(-1,n):
            for arm in (arms if trial<0 else rng.sample(arms,len(arms))):
                tmp=top+'_t';dest=d/f'b{len(rows):03d}'
                env=server.env()if int(options(arm).get('NS_GPU','0'))else {}
                try:outer,t=launch(tag,arm,tmp,root,extra_env=env)
                except RuntimeError:
                    if P(tmp).is_dir():P(tmp).rename(d/('failed_'+dest.name))
                    print('ABORTED',trial,arm,flush=True)
                    raise
                P(tmp).rename(dest)
                data=errpairs(dest,P(stock),hints)
                def tot(k):return sum(int(r[k]or 0)for r in data)
                record=dict(arm=arm,trial=trial,dir=dest.name,full_ms=float(t['full_ms']),outer_ms=outer,
                    n=tot('n'),exact=tot('exact'),both=tot('passboth'),eta=float(t['eta']),attempts=tot('failed_attempts'),
                    retry=tot('retried'),switched=tot('switched'),restarted=tot('restarted'),lost=tot('lost'),last=tot('reported'),work=tot('reported')+tot('lost'),
                    nongrid=tot('bad'),clones=tot('clone'),signature=sha(''.join(r['sha']for r in data).encode()))
                rows.append(record)
                save(d/'runs.csv',rows)
                changed=[(r['idx'],r['reported'],r['lost'],r['cuts'],r['gear5_uniform_mae'])for r in data if r['restarted']or r['switched']]
                print(trial,arm,'full',round(record['full_ms'],2),'valid',record['exact'],record['n'],'work',record['work'],changed,flush=True)
    finally:
        if server is not None:server.close()
if __name__=='__main__':main(*sys.argv[1:])
