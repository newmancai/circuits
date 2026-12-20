"""Repack the official, hash-locked NVIDIA source distribution, headers and license only."""
from pathlib import Path as P
import hashlib,tarfile,io,gzip
root=P('operators/deps')
source=root/'cutlass-4.9.0.tar.gz'
assert hashlib.sha256(source.read_bytes()).hexdigest()=='9d64fe4f29d02b040ee43907b20710e2951c75a9e42c0353fff3428d160ed3a5'
target=P('operators/cutlass-headers.tgz')
files={}
with tarfile.open(source) as t:
    for m in t:
        if not m.isfile():continue
        n=m.name.split('/',1)[1]
        if not (n.startswith('include/') or n in ('LICENSE.txt','LICENSE','NOTICE','README.md')):continue
        assert '\\' not in n and not P(n).is_absolute() and '..' not in P(n).parts
        files['cutlass/'+n]=t.extractfile(m).read()
assert 'cutlass/LICENSE.txt' in files and 'cutlass/include/cutlass/gemm/device/gemm.h' in files
buf=io.BytesIO()
with tarfile.open(fileobj=buf,mode='w') as t:
    for k,v in sorted(files.items()):
        info=tarfile.TarInfo(k);info.mode=0o644;info.size=len(v)
        t.addfile(info,io.BytesIO(v))
b=gzip.compress(buf.getvalue(),compresslevel=6,mtime=0);target.write_bytes(b)
P('operators/vendor.sha256').write_bytes((hashlib.sha256(b).hexdigest()+'  '+target.as_posix()+'\n').encode())
print(len(files),len(b),hashlib.sha256(b).hexdigest())
