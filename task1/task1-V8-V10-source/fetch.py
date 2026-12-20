"""All downloads are public SuiteSparse Matrix Market data. Validate the pinned file on reruns."""
from pathlib import Path
import csv, tarfile, hashlib, subprocess, sys, shutil, concurrent.futures as cf
root=Path(__file__).resolve().parent
cache=root/'archives'
cache.mkdir(exist_ok=True)
def cases():
    for line in (root/'cohorts.txt').read_text().splitlines():
        if not line.strip() or line.startswith('#'):continue
        subset,group,*names=line.split()
        for n in names: yield subset,group,n
def sha(data):
    return hashlib.sha256(data).hexdigest()
def get(item):
    subset,g,n=item
    target=cache/(n+'.tar.gz')
    url='https://sparse.tamu.edu/MM/'+g+'/'+target.name
    mtx=n+'/'+n+'.mtx'
    if not target.exists():
        candidates=[root.parent/'task1'/'matrices'/target.name,root.parent/'asic680k'/target.name]
        extra={'scircuit':'sci.tgz','circuit_4':'c4.tgz'}
        if n in extra:candidates.append(root.parent/'cpu-lab'/extra[n])
        src=next((p for p in candidates if p.exists()),None)
        if src:shutil.copyfile(src,target)
    if not target.exists():
        part=target.with_suffix('.part')
        for base in ('https://sparse.tamu.edu/MM/','https://pub-1f9bd583e51348959c3322c3e515483d.r2.dev/MM/'):
            if subprocess.call(['curl','-fsSL','--connect-timeout','18','--max-time','180','--retry','1','-o',str(part),base+g+'/'+target.name])==0:
                try:
                    with tarfile.open(part) as t:assert t.getmember(mtx).isfile()
                    part.replace(target)
                    break
                except Exception:pass
    if not target.exists():raise RuntimeError(n+' unavailable')
    ash=sha(target.read_bytes())
    if n in locked and ash!=locked[n]['tar_sha256']:raise ValueError('archive digest '+n)
    with tarfile.open(target) as t:
        f=t.getmember(mtx)
        if not f.isfile() or f.size>500_000_000:raise ValueError(mtx)
        data=t.extractfile(f).read()
    mh=sha(data)
    if n in locked and locked[n]['mtx_sha256']!=mh:raise ValueError('matrix digest '+n)
    desc=data[:32768].splitlines()
    header=desc[0].decode('ascii').lower().split()
    assert header[:4]==['%%matrixmarket','matrix','coordinate','real'] and header[4] in ('general','symmetric'),header
    r,c,m=map(int,next(x for x in desc if x and not x.startswith(b'%')).split())
    assert r==c and 0<r<1000000 and 0<m<10000000
    if '--extract' in sys.argv:
        d=root/'mtx'
        d.mkdir(exist_ok=True)
        dst=d/(n+'.mtx')
        if dst.is_symlink():raise ValueError('symlink')
        dst.write_bytes(data)
    print('OK',subset,g,n,r,m,flush=True)
    return [subset,g,n,r,m,header[4],url,ash,mh]
if __name__=='__main__':
    f=root/'inventory.csv'
    locked={r['case']:r for r in csv.DictReader(f.open())} if f.exists() else {}
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        jobs={case:pool.submit(get,case) for case in cases()}
        records=[]
        for case,job in jobs.items():
            try:records.append(job.result())
            except Exception as e:print('ERROR',case,e,flush=True)
    if len(records)==len(jobs):
        if not locked or '--index' in sys.argv:
            with f.open('w',newline='') as h:
                w=csv.writer(h,lineterminator='\n')
                w.writerow('cohort group case n mtx_entries type url tar_sha256 mtx_sha256'.split())
                w.writerows(records)
    else:sys.exit(2)
