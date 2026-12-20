"""Independent refined-grid checks, outside all simulation timing.

Read only the released circuit and the identities of rows selected for the
audit. Reconstruct each deck directly from the parameters and check its
digest against the corresponding original solve. Do not use a candidate,
the reference waveforms, or the solver under test to generate the controls.
"""
from measure import *
from concurrent.futures import ThreadPoolExecutor,as_completed
from expand import instantiate,lib
import expand,newrows,shutil
def deck(row,template):
    t=row['table'];i=int(row['idx'])
    assert re.fullmatch(r'(near|wide)\d{7}',t) and 1<=i<=100
    v=newrows.generate(t[:4],int(t[4:]),template)[0][i-1]
    a,ps,_,z=template
    before=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
    b=instantiate(before,ps,v,z)
    assert sha(b)==row['sha256']
    return b
def modify(b,method,step):
    t=b'.tran 1e-09 5e-05 0 1e-06'
    opts=('.options method='+method+' maxord=2 reltol=1e-6 trtol=1\n.tran 1e-09 5e-05 0 '+step).encode()
    assert method in ('gear','trap') and step in ('1.25e-9','3.125e-10') and b.count(t)==1
    return b.replace(t,opts)
def run(x):
    row,base,method,step,d,path=x
    d.mkdir()
    shutil.copyfile(P('publicsrc/task2')/lib,d/lib)
    b=modify(base,method,step)
    (d/'deck.sp').write_bytes(b)
    a=time.monotonic()
    with (d/'run.log').open('wb')as log:
        r=sp.run([str(path),'-n','-b','-r','run.raw','deck.sp'],cwd=d,env=options('stock'),stdout=log,stderr=sp.STDOUT,timeout=240)
    dt=time.monotonic()-a
    text=(d/'run.log').read_bytes()
    assert r.returncode==0 and b'aborted'not in text,(d,r.returncode)
    data=(d/'run.raw').read_bytes()
    (t,y,u),body=waves.wave(data)
    assert all(0<b-a<=float(step)*1.00001 for a,b in zip(t,t[1:]))
    return dict(**row,method=method,step=step,case=d.name,deck=sha(b),points=len(t),elapsed=dt,
                out=y[-1],inp=u[-1],binary=sha(data),body=body)
def main(folder):
    top=P(folder);top.mkdir()
    template=expand.load();tasks=[]
    path=P('fork47/orig').resolve(strict=True)
    plan=P('nextsp/tables/refine_plan.csv')
    data=load(plan)
    assert len(data)==len(set((r['table'],r['idx'])for r in data))==55
    config=dict(host=socket.gethostname(),cpu=sorted(os.sched_getaffinity(0)),plan=sha(plan.read_bytes()),
                exe=sha(path.read_bytes()),model=sha((P('publicsrc/task2')/lib).read_bytes()))
    (top/'config.json').write_text(json.dumps(config,indent=2))
    for j,row in enumerate(data):
        b=deck(row,template)
        steps=['1.25e-9']
        # Extra refinement for two diagnosed trajectories. No parameter
        # or execution policy changes are made in a measured solver run.
        if (row['table'],row['idx'])in {('near4958074','19'),('near4682697','86')}:steps+=['3.125e-10']
        for k,step in enumerate(steps):
            for method in ('gear','trap'):
                tasks.append((row,b,method,step,top/f'c{j:02d}_{method}_{k}',path))
    results=[]
    with ThreadPoolExecutor(max_workers=min(12,len(config['cpu'])))as pool:
        for f in as_completed([pool.submit(run,t)for t in tasks]):
            row=f.result()
            results.append(row)
            print('FINE',len(results),row['case'],row['points'],round(row['elapsed'],3),flush=True)
    save(top/'checks.csv',sorted(results,key=lambda r:r['case']))
    print('FINE_OK',len(results))
if __name__=='__main__':main(*sys.argv[1:])
