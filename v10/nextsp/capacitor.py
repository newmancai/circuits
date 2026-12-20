"""Generate *extra* sweeps. Every row differs and needs its own transient.
No waveform is read. The only borrowed inputs are the released parameter rows."""
from measure import *
from expand import load as parse,lib
import shutil
def build(dst,groups=10,seed=974803):
    d=P(dst);groups=int(groups);seed=int(seed)
    assert 1<=groups<=94
    d.mkdir()
    src=P('publicsrc/task2');a,ps,original,z=parse(src)
    index=ps.index('c_CM2')
    candidates={}
    for j,v in enumerate(original):
        k=tuple(float(x)for i,x in enumerate(v)if i!=index)
        candidates.setdefault(k,j)
    rng=random.Random(seed)
    chosen=rng.sample(list(candidates.values()),groups)
    order=chosen*(100//groups)+chosen[:100%groups]
    rng.shuffle(order)
    vals=[float(v[index])for v in original]
    table=[]
    for j in order:
        v=original[j][:]
        v[index]=format(rng.uniform(min(vals),max(vals)),'.12e')
        table.append(v)
    assert len(set(map(tuple,table)))==100
    for n in [8,16,100]:
        text=a+'.data ps\n'+' '.join(ps)+'\n'+''.join(' '.join(t)+'\n'for t in table[:n])+'.enddata\n'+z.lstrip('\n')
        (d/f'public{n:02d}.sp').write_text(text)
    with (d/'sweep.csv').open('w',newline='')as f:
        w=csv.writer(f);w.writerow(['row_id','golden']+ps)
        for i,v in enumerate(table,1):w.writerow([i,f'golden/test_{i:03d}_tran.out']+v)
    shutil.copyfile(src/lib,d/lib)
    assert parse(d)[2]==table
    note=dict(source='synthetic capacitor sweep using Public100 DC settings',seed=seed,
              groups=groups,original_rows=[j+1 for j in order],column=index,interval=[min(vals),max(vals)],
              unique=100,input_sha=sha((d/'public100.sp').read_bytes()))
    (d/'derived.json').write_text(json.dumps(note,indent=2))
    print('CAP_TABLE',groups,note['interval'],note['input_sha'])
if __name__=='__main__':build(*sys.argv[1:])
