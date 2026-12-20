"""Offline extraction of verified coefficient matrices and unmodified public RHS files."""
from pathlib import Path as P
import csv,tarfile,hashlib,sys,os
os.chdir(P(__file__).resolve().parent)
if not __debug__:sys.exit('Run with Python assertions enabled')
def sha(f):
    h=hashlib.sha256()
    with f.open('rb') as stream:
        for block in iter(lambda:stream.read(1<<20),b''):h.update(block)
    return h.hexdigest()
def put(path,data,expected):
    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError(path)
    if path.is_symlink():raise ValueError('unsafe destination '+str(path))
    if path.exists():
        if sha(path)!=expected:raise ValueError('choose a clean directory, file differs '+str(path))
    else:
        with path.open('xb') as f:f.write(data)
def main():
    root=P('examples')
    if root.is_symlink():sys.exit('examples may not be a symlink')
    root.mkdir(exist_ok=True)
    files=['demo2.csv'] if '--all' not in sys.argv else ['inventory.csv','external/inventory.csv','more/inventory.csv']
    names={};nr=0;nb=0
    for lock in files:
        for v in csv.DictReader(P(lock).open(encoding='utf-8-sig')):
            c=v['case']
            assert c and all(a.isalnum() or a in '_-.' for a in c) and c not in names
            names[c]=True
            tar=next((P(s,c+'.tar.gz') for s in ('archives','external/archives','more/archives') if P(s,c+'.tar.gz').is_file()),None)
            if not tar or sha(tar)!=v['tar_sha256']:sys.exit('Missing or invalid archive '+c)
            with tarfile.open(tar) as z:
                for tag in ('','_b','_x'):
                    key=c+'/'+c+tag+'.mtx'
                    if tag and key not in z.getnames():continue
                    e=z.getmember(key)
                    assert e.isfile() and 0<e.size<=500000000
                    blob=z.extractfile(e).read()
                    h=v['mtx_sha256'] if not tag else hashlib.sha256(blob).hexdigest()
                    put(root/(c+tag+'.mtx'),blob,h)
                    if tag=='_b':
                        nr+=1
                        nb+=int(next(l for l in blob.splitlines() if l and not l.startswith(b'%')).split()[1])
                    del blob
            print('extracted',c,flush=True)
    print('matrices',len(names),'original RHS files',nr,'columns',nb)
if __name__=='__main__':main()
