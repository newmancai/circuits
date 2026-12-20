"""Black-box acceptance on authorized local contest data. No input or solution is archived."""
import argparse, concurrent.futures as cf, csv,os,re,subprocess as sp,sys,math,time,shutil
from pathlib import Path
from array import array
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'v11'))
from audit import compare,signals,table
from run import path
p=argparse.ArgumentParser()
p.add_argument('out',type=Path)
p.add_argument('task1',type=Path)
p.add_argument('task2',type=Path)
p.add_argument('part',choices=['matrix','sweep','mixed','all'])
a=p.parse_args()
out=a.out.resolve()
out.mkdir(parents=True,exist_ok=False)
rows=[]
def invoke(name,files,target,*extra,hidden=False,expected=0):
    start=time.perf_counter()
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    if hidden:env['CUDA_VISIBLE_DEVICES']='-1'
    r=sp.run([sys.executable,root/'spicex',*files,*extra,'--explain','-o',target],env=env,
             stdout=sp.PIPE,stderr=sp.STDOUT,text=True,timeout=600)
    wall=time.perf_counter()-start
    (out/(name+'.log')).write_text(r.stdout)
    if (not expected and r.returncode)or(expected and (not r.returncode or target.exists())):raise RuntimeError(name+' '+r.stdout[-420:])
    def grab(k,default=''):
        m=re.search(r'\b'+k+r'=([^ \n]+)',r.stdout)
        return m[1] if m else default
    row=dict(test=name,wall=wall,backend=grab('backend'),max_eta=grab('max_eta'),gpu_cases=grab('gpu_cases'),cpu_retries=grab('cpu_retries'),rc=r.returncode)
    rows.append(row)
    print(name,round(wall,3),row['backend'],row['max_eta'],flush=True)
    return row
def matrix():
    m=a.task1
    for data in csv.DictReader((m/'cases.csv').open(encoding='utf-8-sig')):
        tag=data['case']
        src=m/data['input']
        if tag=='ASIC_100k':
            src=Path(shutil.copyfile(src,out/'anonymous.in'))
            invoke('missing_rhs',[src],out/'missing.mtx',expected=1)
        dest=out/(tag+'.mtx')
        r=invoke(tag,[src],dest,'--rhs',m/data['rhs'])
        with dest.open() as f:
            next(f);n,nrhs=map(int,next(f).split())
            x=array('d',map(float,f))
        ref=array('d',map(float,(m/data['reference']).read_text().split()))
        assert len(x)==len(ref)==n and nrhs==1
        r['rel2']=math.sqrt(math.fsum((u-v)**2 for u,v in zip(ref,x))/math.fsum(v*v for v in ref))
        if tag=='ASIC_100k':
            invoke('cpu_only',[src],out/'cpu.mtx','--rhs',m/data['rhs'],hidden=True)
        table(out/'accept.csv',rows)
    A=out/'tiny.mtx';B=out/'rhs.mtx';X=out/'two.mtx'
    A.write_text('%%MatrixMarket matrix coordinate real general\n2 2 4\n1 1 3\n2 1 1\n1 2 -1\n2 2 5\n')
    B.write_text('%%MatrixMarket matrix array real general\n2 2\n1\n11\n-3\n-1\n')
    invoke('two_rhs',[A],X,'--mode','solve','--rhs',B)
    sol=list(map(float,X.read_text().splitlines()[2:]))
    assert len(sol)==4 and max(abs(i-j)for i,j in zip(sol,(1,2,-1,0)))<1.e-13
def sweep():
    m=a.task2.resolve()
    def grade(folder,j):
        n=f'test_{j:03d}_tran.out'
        p=sp.run([sys.executable,m/'scripts/verify_waveform.py',m/'golden'/n,folder/n,'--quiet'],
                 stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
        return int(p.returncode==0 and 'pass=2 fail=0' in p.stdout)
    for name,extra in (('public',[]),('public_fast',['--fast'])):
        for j in range(3):
            label=f'{name}_{j}'
            folder=out/label
            r=invoke(label,[m/'public100.sp'],folder,*extra)
            assert len(list(folder.glob('*.raw')))==100
            if not j:
                with cf.ThreadPoolExecutor(max_workers=12)as pool:
                    r['passed']=sum(pool.map(lambda i:grade(folder,i),range(1,101)))
                print('graded',r['passed'],flush=True)
            else:
                r['repeat_equal']=sum((folder/f'test_{i:03d}_tran.out').read_bytes()==(out/(name+'_0')/f'test_{i:03d}_tran.out').read_bytes() for i in range(1,101))
            table(out/'accept.csv',rows)
def mixed():
    names=['c432','c880','c499','c1355']
    decks=[path(n)for n in names]
    for tag,files,options in [('single',decks[:1],[]),('combo',decks,[]),('combo_fast',decks,['--fast'])]:
        r=invoke(tag,files,out/tag,*options)
        q=[compare(signals(root/'work/runs/ref'/names[k]/'data.raw'),signals(out/tag/f'test_{k+1:03d}.raw')) for k in range(len(files))]
        r.update(max_V=max(x['max_V']for x in q),exact=sum(x['exact'] for x in q))
    demo=out/'other.cir'
    demo.write_text('RC step\nV1 src 0 pulse(0 1 1n 1n 1n 10n 30n)\nR1 src node 2k\nC1 node 0 1p\n.tran 0.1n 30n\n.print tran v(node)\n.end\n')
    invoke('unseen',[demo],out/'rc','--fast')
    assert signals(out/'rc/test_001.raw')[1][-1][0]==float('3e-8') or abs(signals(out/'rc/test_001.raw')[1][-1][0]-3e-8)<1e-20
    bad=out/'bad.cir'
    bad.write_text('RC\n.tran 1n 2n sweep data=p\n.data p\nA B\n1\n.enddata\n.end\n')
    invoke('bad_row',[bad],out/'bad_results',expected=1)
for f in (matrix,sweep,mixed):
    if a.part in (f.__name__,'all'):
        f()
        table(out/'accept.csv',rows)
