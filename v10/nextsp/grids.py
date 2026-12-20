"""Compare clocks and voltages without selecting a preferred physics model."""
from summarize import ROOT,read,write,med
import re,math,tarfile
def trace(b):
    a=[list(map(float,row.split()[1:4]))for row in b.splitlines() if row[:1].isdigit()]
    assert len(a)>1 and a[0][0]==0 and abs(a[-1][0]-5.e-5)<1e-14
    assert all(len(r)==3 and all(map(math.isfinite,r)) for r in a)
    assert all(r[0]<s[0] for r,s in zip(a,a[1:]))
    return a
def main():
    public=ROOT.parent/'publicsrc'/'task2'
    original=(public/'public100.sp').read_text(encoding='ascii')
    step,stop,start,tmax=map(float,re.search(r'(?im)^\.tran\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+sweep',original).groups())
    assert tmax==1.e-6 and stop==5.e-5
    q=[]
    with read('g0010','prR')as z:
        for j in range(1,101):
            n=f'test_{j:03d}_tran.out'
            a=trace((public/'golden'/n).read_bytes())
            b=z.extractfile('prR/b000/'+n).read()
            assert b==z.extractfile('prR/b003/'+n).read()
            c=trace(b)
            info=dict(case=j,initial_abs_uV=1.e6*abs(a[0][1]-c[0][1]),end_diff_mV=1.e3*(c[-1][1]-a[-1][1]))
            for name,w in [('archive',a),('stock',c)]:
                dt=[y[0]-x[0] for x,y in zip(w,w[1:])]
                info.update({name+'_samples':len(w),name+'_first_ns':dt[0]*1.e9,
                             name+'_max_us':max(dt)*1.e6,name+'_over_1us':sum(v>1.001*tmax for v in dt)})
            q.append(info)
    write('grid',q)
    print('archive,stock',*[sum(bool(r[n+'_over_1us'])for r in q)for n in ['archive','stock']])
    print('median',*[med(q,k)for k in q[0] if k!='case'])
    print('last higher',sum(r['end_diff_mV']>0 for r in q))
    with tarfile.open(ROOT.parent/'archives/ngspice-47.tar.gz')as z:
        base='ngspice-47/src/spicelib/analysis/'
        a=z.extractfile(base+'dctran.c').read()
        b=z.extractfile(base+'traninit.c').read()
        assert b'ckt->CKTdelta = MIN(ckt->CKTdelta,ckt->CKTmaxStep);'in a
        assert b'job->TRANmaxStep;'in b
if __name__=='__main__':main()
