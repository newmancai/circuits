"""Full CPU + CUDA closed-loop benchmark. The replay harness is never invoked.
Warm results exclude only the already running CUDA sidecar. A fresh sidecar
per invocation measures cold start and teardown as well."""
from measure import *
import select,tempfile
def now():return time.monotonic_ns()
class Service:
    def __init__(self,exe,ng,log,defer=False):
        self.log=log
        self.gen=0
        self.t0=now()
        self.file=tempfile.NamedTemporaryFile(dir='/dev/shm',prefix='nx_')
        self.fp=log.open('wb')
        num=int(os.getenv('NX_SLOTS',100))
        poll=int(os.getenv('NX_SLEEP',3000))
        self.proc=sp.Popen([exe,self.file.name,str(ng),str(num),str(poll)],stdin=sp.PIPE,stdout=sp.PIPE,stderr=self.fp)
        self.ready=False
        if not defer:self.wait_ready()
    def wait_ready(self,timeout=120):
        if self.ready:return True
        try:
            if not select.select([self.proc.stdout],[],[],timeout)[0]:
                if timeout==0:return False
                raise TimeoutError('resident start')
            line=self.proc.stdout.readline()
            self.fp.write(line);self.fp.flush()
            if not line.startswith(b'READY '):raise RuntimeError(self.log.read_text()[-800:])
            self.t1=now();self.startup=(self.t1-self.t0)*1.e-6
            self.ready=True
            print(line.decode().strip(),'startup_ms',round(self.startup,3),flush=True)
            return True
        except BaseException:
            if self.proc.poll()is None:self.proc.terminate()
            self.proc.wait(timeout=15);self.file.close();self.fp.close()
            raise
    def env(self):
        self.gen+=1
        return {'NS_CHANNEL':self.file.name,'NS_GEN':str(self.gen)}
    def close(self):
        before=now()
        if self.fp.closed:return 0.
        if not self.ready:self.wait_ready()
        try:
            stdout,_=self.proc.communicate(input=b'\n',timeout=30)
            self.fp.write(stdout);self.fp.flush()
            if self.proc.returncode:raise RuntimeError(self.log.read_text()[-1000:])
            assert all(int(x)==0 for x in re.findall(rb'active=(\d+)',stdout))
        except BaseException:
            if self.proc.poll()is None:self.proc.kill()
            self.proc.wait(timeout=15);raise
        finally:self.file.close();self.fp.close()
        self.t2=now()
        return (self.t2-before)*1.e-6

def metrics(dst,n):
    cases=load(dst/'cases.csv')
    src=load(dst/'counters.csv')
    rows=[r for c,r in zip(cases,src)if int(c['clone'])==0]
    def num(r,k):return int(float(r.get(k,'0')))
    def total(k):return sum(num(r,k)for r in rows)
    assert len(src)==len(cases)==100
    assert all(num(r,'sent')==num(r,'accept')+num(r,'rollback')for r in rows)
    assert total('timeout')==0
    if n:
        assert total('sent')>0 or (rows and total('withheld')==len(rows))
        used=0
        for r in rows:used|=num(r,'mask')
        assert used<(1<<n)
    else:used=0
    out={k:total(k)for k in 'eligible tried sent accept gpu exec stop error rollback drop proof move hit bytes elapsed model stamp lu conv device cpu_tail direct_steps direct_sent remote'.split()}
    out.update(roots=max(num(r,'roots') for r in rows),withheld=total('withheld'))
    ev=load(dst/'events.csv')
    runtime=sorted((int(e['stop_ns'])-int(e['start_ns']))/1.e6 for e in ev)
    out.update(cards_used=used.bit_count(),p95=runtime[94],maxcase=runtime[-1],first_ms=runtime[0])
    return out
def main(tag,exe,path,n,methods,reps='0',mode='warm',root='publicsrc/task2'):
    n=int(n);reps=int(reps);d=P(path);d.mkdir()
    arms=methods.split(',')
    assert 1<=n<=8 and 0<=reps<=30 and mode in ('warm','cold')
    assert len(os.sched_getaffinity(0))==16
    host=socket.gethostname()
    meta=dict(host=host,tag=tag,exe=exe,cards=n,mode=mode,arms=arms,reps=reps,cpu=sorted(os.sched_getaffinity(0)),
        source_hash=sha((P(root)/'public100.sp').read_bytes()),gpus=os.getenv('CUDA_VISIBLE_DEVICES',''),bin=sha(P(exe).read_bytes()))
    (d/'config.json').write_text(json.dumps(meta))
    if root=='publicsrc/task2':
        launch(tag,'stock',path+'_s',root);P(path+'_s').rename(d/'stock')
    else:
        from batch import run
        run(d/'stock',backend='klu',clients=16,root=root,binpath='fork47/orig')
    server=None;cache={};results=[]
    try:
        if mode=='warm':server=Service(exe,n,d/'service.log')
        rng=random.Random(425407+sum(map(ord,host))+n)
        for trial in range(-1,reps):
            for arm in (arms if trial<0 else rng.sample(arms,len(arms))):
                accel=int(options(arm).get('NS_GPU',0))>0
                tmp=path+'_t'
                dst=d/f'{len(results):03d}_{arm}'
                start=now()
                if mode=='cold' and accel:server=Service(exe,n,d/(dst.name+'.service.log'))
                extra=server.env()if accel else None
                outer,t=launch(tag,arm,tmp,root,extra_env=extra)
                setup=teardown=0.
                if mode=='cold' and accel:
                    setup=server.startup;current=server;server=None
                    teardown=current.close()
                elapsed=(now()-start)*1e-6
                P(tmp).rename(dst)
                row=collect(dst,d/'stock',arm,trial,t,outer,cache,True)
                row.update(mode=mode,cards=n if accel else 0,all_ms=elapsed,start_ms=setup,stop_ms=teardown,**metrics(dst,n if accel else 0))
                if int(options(arm).get('NS_VERIFY',0)):assert row['proof']==row['accept']
                results.append(row);save(d/'runs.csv',results)
                print(f"{arm:33} trial={trial} full={row['full_ms']:.2f} outer={outer:.2f} all={elapsed:.2f} dc={row['dc']} sent={row['sent']} gpu={row['gpu']} exec={row['exec']} rollback={row['rollback']} proof={row['proof']} cards={row['cards_used']} move={row['move']} exact={row['exact']} both={row['both']} retry={row['retries']}",flush=True)
    finally:
        if server is not None:server.close()
    print('HYBRID_DONE',len(results))
if __name__=='__main__':main(*sys.argv[1:])
