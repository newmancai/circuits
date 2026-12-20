"""Run from this directory after placing the four input archives listed in README.md."""
from pathlib import Path
import csv,hashlib,tarfile,zipfile,io
def check(file,expected):
    if hashlib.sha256(Path(file).read_bytes()).hexdigest()!=expected:raise ValueError('checksum '+file)
check('cktso-lock.zip','0eb45c1c838b27c9d10a140fc613a0c2c81c0451bf1c67704e47710f05b56976')
check('ngspice-47.tar.gz','894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f')
with tarfile.open('common.tgz','w:gz') as bundle:
    with zipfile.ZipFile('cktso-lock.zip') as z:
        for name in ('include/cktso.h','rocky8_x64_gcc850/libcktso.so','license/cktso.lic'):
            key,=[s for s in z.namelist() if s.endswith('/'+name)]
            data=z.read(key);ti=tarfile.TarInfo(Path(name).name);ti.size=len(data);ti.mode=0o600
            bundle.addfile(ti,io.BytesIO(data))
    with tarfile.open('ngspice-47.tar.gz') as t:
        for f in t:
            if f.isfile() and f.name.startswith(('ngspice-47/src/maths/KLU/','ngspice-47/src/include/ngspice/')):
                bundle.addfile(f,t.extractfile(f))
    bundle.add('matrices.sha256')
d=Path('mtx');d.mkdir(exist_ok=True)
with tarfile.open('inputs.tar') as t:
    for r in csv.DictReader(open('sources.csv')):
        name=r['case'];data=t.extractfile(name+'.tar.gz').read()
        if hashlib.sha256(data).hexdigest()!=r['sha256']:raise ValueError(name)
        with tarfile.open(fileobj=io.BytesIO(data)) as f:
            (d/(name+'.mtx')).write_bytes(f.extractfile(name+'/'+name+'.mtx').read())
