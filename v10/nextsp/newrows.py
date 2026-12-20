"""Fresh interpolation for row-disjoint tests at the same circuit topology.
The formulation is fixed before simulating. No output file is consulted.
Preserve the original multiplicities. A pair must differ in at least one
continuous coordinate. The entire parameter vector is compared numerically.
"""
import csv,hashlib,random,shutil
from pathlib import Path as P
from expand import load,lib
ROOT=P('publicsrc/task2')
def seeds(n,start):
    assert n>0 and start>=0 and start+n<=256
    pool=random.Random(412758439).sample(range(1000000,9999999),256)
    return [('near'if i%2==0 else 'wide',pool[i])for i in range(start,start+n)]
def generate(mode,seed,template):
    assert mode in ('near','wide')
    a,ps,original,z=template
    indices=[j for j,p in enumerate(ps)if not p.startswith('m_')]
    gen=random.Random(seed)
    first=list(range(100));gen.shuffle(first)
    values=[];pairs=[]
    for i in first:
        x=original[i]
        while True:
            j=gen.randrange(100)
            y=original[j]
            if any(float(x[k])!=float(y[k])for k in indices):break
        w=gen.uniform(.02,.08)if mode=='near'else gen.uniform(.25,.75)
        v=[l if name.startswith('m_')or l==r else format((1.-w)*float(l)+w*float(r),'.12e')
           for name,l,r in zip(ps,x,y)]
        values.append(v);pairs.append([i+1,j+1,w])
    assert len(set(tuple(map(float,v))for v in values))==100
    return values,pairs
def deck(template,x):
    a,ps,_,z=template
    return (a+'.data ps\n'+'\n'.join(' '.join(r)for r in [ps]+x)+'\n.enddata\n'+z.lstrip('\n')).encode('utf-8')
def derive(folder,mode,seed):
    template=load(ROOT)
    x,pairs=generate(mode,seed,template)
    folder.mkdir()
    for n in [8,16,100]:(folder/f'public{n:02d}.sp').write_bytes(deck(template,x[:n]))
    with (folder/'sweep.csv').open('w',newline='')as f:
        w=csv.writer(f);w.writerow(['row_id','golden']+template[1])
        for i,v in enumerate(x,1):w.writerow([i,f'golden/test_{i:03d}_tran.out']+v)
    shutil.copyfile(ROOT/lib,folder/lib)
    assert load(folder)[2]==x
    return dict(source='derived',mode=mode,seed=seed,unique=len(x),pairs=pairs,
                input_sha=hashlib.sha256(deck(template,x)).hexdigest())
