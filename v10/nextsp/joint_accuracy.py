"""Independent assessment of the seven numerical variants used for placement."""
from mathtest import *
from concurrent.futures import ProcessPoolExecutor
def compute(tag='pureWarm',assessment='jointGrade',evidence='jointOne',prefix='joint'):
    public=ROOT.parent/'publicsrc/task2'
    with read('g0010',assessment) as z:
        grades=records(z,tag+'/graded/index.csv')
        proof={}
        for r in grades:
            assert r['script_sha']==digest((public/'scripts/verify_waveform.py').read_bytes())
            q=records(z,tag+'/graded/'+r['model']+'/verification.csv')
            assert [int(t['row'])for t in q]==list(range(1,101))
            assert digest(''.join(i['sha']for i in q).encode())==r['signature']
            proof[r['model']]=q
    files={}
    for host in HOSTS:
        with read(host,evidence)as z:
            for p in z.getmembers():
                if p.name.endswith('_tran.out'):
                    b=get(z,p.name)
                    assert files.setdefault(p.name,b)==b
    fine={};tight={}
    for coll,dataset,sub in [(fine,'publicFine','fidelity'),(tight,'tight47','tight47')]:
        with read('g0010',dataset)as z:
            check={(int(r['case'].removeprefix('sample')),r['mode']):r for r in records(z,sub+'/controls.csv')}
            for p in z.getmembers():
                if not p.name.endswith('/run.raw'):continue
                _,name,mode,_=p.name.split('/')
                row=check[int(name[6:]),mode];b=get(z,p.name)
                assert row['status']=='0'and digest(waves.export(b)[0])==row['sha']
                coll[int(name[6:]),mode]=b
    tasks=[]
    for i in range(1,101):
        f=f'test_{i:03d}_tran.out'
        methods=[]
        for r in grades:
            model=r['model'];arm=model if model=='strict'else model+'_tight-'+model[-1]
            methods.append((arm,proof[model][i-1],files[r['batch']+'/'+f]))
        tasks.append((i,methods,[fine[i,s]for s in ('gear5','trap5')],[tight[i,s]for s in ('lte1','lte2')],
                  files[tag+'/r0000/b0000/'+f],(public/'golden'/f).read_bytes()))
    rows=[];out=[]
    with ProcessPoolExecutor(max_workers=min(4,os.cpu_count()or 1))as pool:
        for a in pool.map(score,tasks):rows.extend(a)
    labels='script archive original exact peer peer_exact fine_both fine_full'.split()
    for r in grades:
        model=r['model'];batch=[q for q in rows if q['arm'].split('_')[0]==model]
        assert len(batch)==100 and sumv(batch,'script')==int(r['script'])
        out.append(dict(model=model,signature=r['signature'],**{k:sumv(batch,k)for k in labels},
               max_peer_mV=maxv(batch,'peer_mV'),median_integral_mV=med(batch,'fine_integral_mV'),
               max_integral_mV=maxv(batch,'fine_integral_mV'),
               max_two_mV=max(maxv(batch,'fine_ref_mV'),maxv(batch,'fine_uniform_mV')),
               max_peak_mV=maxv(batch,'fine_peak_mV'),min_corr=minimum(batch,'fine_corr')))
    write(prefix+'_accuracy_rows',rows);write(prefix+'_accuracy',out)
if __name__=='__main__':
    compute()
    compute('gateWarm','gateGrade','gateOne','gate')
    compute('meshWarm','meshGrade','meshOne','mesh')
    compute('trailWarm','trailGrade','trailOne','trail')
