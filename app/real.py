"""End-to-end tests with unmodified Matrix Market right hand sides."""
from pathlib import Path
import argparse,csv,hashlib,re,shutil,subprocess,sys,tarfile,time
p=argparse.ArgumentParser()
p.add_argument('archives',type=Path)
p.add_argument('out',type=Path)
a=p.parse_args()
a.out.mkdir(exist_ok=False,parents=True)
cli=Path(__file__).resolve().parents[1]/'spicex'
names='TSOPF_FS_b39_c30 TSOPF_RS_b9_c6 TSOPF_RS_b39_c7 TSOPF_RS_b162_c3 TSOPF_RS_b300_c2'.split()
with (a.out/'real.csv').open('w',newline='')as f:
    writer=csv.writer(f)
    writer.writerow('case sha256 columns backend seconds eta component status'.split())
    for j,name in enumerate(names):
        archive=a.archives/(name+'.tar.gz')
        A=a.out/f'anonymous{j}.input'
        B=a.out/f'vector{j}.input'
        dest=a.out/f'x{j}.mtx'
        with tarfile.open(archive)as z:
            for suffix,target in [('',A),('_b',B)]:
                with z.extractfile(name+'/'+name+suffix+'.mtx') as src,target.open('xb') as dst:
                    shutil.copyfileobj(src,dst)
        with B.open()as b:
            cols=int(next(l for l in b if not l.startswith('%')).split()[1])
        start=time.perf_counter()
        r=subprocess.run([sys.executable,cli,A,'--rhs',B,'--explain','-o',dest],
                         stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=360)
        elapsed=time.perf_counter()-start
        (a.out/(name+'.log')).write_text(r.stdout)
        print(name,cols,round(elapsed,3),r.returncode,flush=True)
        if r.returncode:raise RuntimeError(r.stdout[-420:])
        backend=re.search(r'backend=(KLU|X2) columns=',r.stdout)[1]
        check=subprocess.run([cli.parent/'work/bin/verify',A,B,dest],check=True,stdout=subprocess.PIPE,text=True)
        pairs=re.findall(r' eta=([.eE0-9+-]+) component=([.eE0-9+-]+)',check.stdout)
        assert len(pairs)==cols
        eta,component=[max(map(float,v))for v in zip(*pairs)]
        writer.writerow([name,hashlib.sha256(archive.read_bytes()).hexdigest(),cols,backend,elapsed,eta,component,r.returncode])
        f.flush()
