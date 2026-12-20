"""Copy actual NGSPICE 47 CSC matrices, RHS and captured KLU solutions losslessly.
No waveforms, LU permutations, device stamps or solver state are needed here.
Run only to rebuild the delivered *.frames.gz files from the AC capture bundle.
"""
import csv,gzip,hashlib,struct,sys,pathlib
from collections import Counter
p=pathlib.Path
src=p(sys.argv[1]) if len(sys.argv)>1 else p('../ac-h200/data')
dst=p(__file__).resolve().parent
def hashbytes(b):return hashlib.sha256(b).hexdigest()
evidence=[]
for c in ['adder','ro17','c432']:
    v=(src/(c+'.bin')).read_bytes()
    magic,n,m,stamps,ni,nf,sa,sb,pad=struct.unpack_from('<9i',v)
    assert magic==0x41433032 and n>0 and m>0 and nf>0
    a=4*(9+ni)
    ends=struct.unpack_from('<%di'%ni,v,36)
    lens=[v-u for u,v in zip((0,)+ends,ends)]
    assert sum(lens)==nf
    steps=(src/c/'steps.csv').read_bytes()
    calls=list(csv.DictReader(steps.decode().splitlines()))
    assert [int(r['instance']) for r in calls]==[i for i,leni in enumerate(lens) for _ in range(leni)]
    (dst/(c+'.steps.csv')).write_bytes(steps)
    length=(n+1+m)*4
    start=(a+length+4*sa+4*sb+7)&~7
    stride=(m+2*n+stamps)*8
    assert len(v)==start+nf*stride
    out=dst/(c+'.frames.gz')
    raw=hashlib.sha256()
    with open(out,'wb') as f,gzip.GzipFile(filename='',mode='wb',fileobj=f,mtime=0,compresslevel=6) as z:
        def push(chunk):z.write(chunk);raw.update(chunk)
        push(struct.pack('<5i',0x53504931,n,m,ni,nf))
        push(v[36:a+length])
        digests=[set() for _ in range(3)]
        for t in range(nf):
            k=start+t*stride
            frame=v[k:k+8*(m+2*n)]
            push(frame)
            for ix,chunk in enumerate((frame[:m*8],frame[m*8:(m+n)*8],frame[(m+n)*8:])):
                digests[ix].add(hashbytes(chunk))
    evidence.append(dict(case=c,n=n,nnz=m,instances=ni,frames=nf,shortest=min(lens),longest=max(lens),
        unique_A=len(digests[0]),unique_b=len(digests[1]),unique_x=len(digests[2]),
        capture_sha256=hashbytes(v),steps_sha256=hashbytes(steps),frames_sha256=raw.hexdigest(),gzip_sha256=hashbytes(out.read_bytes())))
    print(c,ni,nf,out.stat().st_size)
with (dst/'index.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=evidence[0].keys());w.writeheader();w.writerows(evidence)
