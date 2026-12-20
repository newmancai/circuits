"""Frozen stress seeds and a five-second stock screening bound. All input
rows are preserved. Use scan.py for full-table validation and slow.py for
long diagnostics without a change in integration options."""
from measure import *
from batch import run
import batch
from expand import load as expand_load

class Limited:
    """Cap each fresh reference process, preserving its own output.
    A timeout gets a separate marker and never counts as a success."""
    def __getattr__(self,k):return getattr(sp,k)
    def run(self,cmd,*a,**kw):
        if P(cmd[0]).name!='orig':return sp.run(cmd,*a,**kw)
        try:return sp.run(cmd,*a,timeout=5,**kw)
        except sp.TimeoutExpired:
            d=P(kw['cwd']);(d/(P(cmd[-2]).stem+'.timeout')).write_text('reference over 5 s')
            return sp.CompletedProcess(cmd,124)
batch.sp=Limited()
def seeds(label,n,offset):
    if label=='dev':
        a=random.Random(20261220).sample(range(1000000,9999999),16)
        b=random.Random(18490201).sample(range(1000000,9999999),24)
        seq=[('local',k)for k in a+b[:12]]+[('mix',k)for k in b[12:]]
    elif label in ['test','frontier','pilot','fresh']:
        seed={'test':190056658,'frontier':217121920,'pilot':78919275,'fresh':345836123}[label]
        seq=[('mix'if j%2 else 'local',k)for j,k in enumerate(random.Random(seed).sample(range(1000000,9999999),256))]
    elif label=='clone':
        seq=[(k,3829619+i) for i in range(100)for k in ['permute','clone25','clone50','clone66']]
    else:raise ValueError(label)
    assert offset>=0 and n>0 and n+offset<=len(seq)
    return seq[offset:offset+n]
