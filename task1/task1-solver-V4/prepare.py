"""Prepare pinned local inputs. No download and no untrusted archive paths extracted."""
from pathlib import Path
import hashlib,tarfile,zipfile,shutil,csv,sys
here=Path(__file__).resolve().parent
deps=Path(sys.argv[1]).resolve()
def check(p,digest):
    if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('unexpected SHA256 '+str(p))
def files(name,sha,parts):
    z=deps/name
    check(z,sha)
    with zipfile.ZipFile(z) as h:
        for rel in parts:
            member,=[x for x in h.namelist() if x.count('/')==rel.count('/')+1 and x.endswith('/'+rel)]
            target=here/Path(rel).name
            if target.is_symlink():raise ValueError('run in a fresh directory')
            target.write_bytes(h.read(member))
files('cktso-lock.zip','0eb45c1c838b27c9d10a140fc613a0c2c81c0451bf1c67704e47710f05b56976',
      ('include/cktso.h','rocky8_x64_gcc850/libcktso.so','license/cktso.lic'))
files('cktgpu-lock.zip','410b5aee04c8f80e057abb8b264c7879a349e0c5c181259ec8766fd55664dbb2',
      ('cktso-gpu.h','libcktsogpu.so'))
out=here/'mtx'
out.mkdir(exist_ok=True)
for row in csv.DictReader((here/'sources.csv').open(encoding='utf-8-sig')):
    case=row['case']
    archive=deps/(case+'.tar.gz')
    check(archive,row['sha256'])
    with tarfile.open(archive) as t,(out/(case+'.mtx')).open('wb') as f:
        shutil.copyfileobj(t.extractfile(case+'/'+case+'.mtx'),f)
for line in (here/'matrices.sha256').read_text().splitlines():
    sha,name=line.split()
    check(out/name,sha)
print('Checked all ten CSR input files (Matrix Market) and both dependency archives.')
