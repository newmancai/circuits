"""Extract only the original right-hand sides from pinned Matrix Market archives."""
import tarfile, csv, hashlib, pathlib, sys, os
p=pathlib.Path
os.chdir(p(__file__).resolve().parent)
dest=p(sys.argv[1] if len(sys.argv)>1 else 'rhs')
dest.mkdir(exist_ok=True)
with open('inventory.csv',encoding='utf-8-sig') as h, (dest/'index.tsv').open('w',encoding='utf8',newline='') as f:
    for row in csv.DictReader(h):
        n=row['case']
        a=p('archives',n+'.tar.gz')
        if not a.exists() and row['cohort']=='original' and n not in ('add32','bcircuit'):continue
        assert hashlib.sha256(a.read_bytes()).hexdigest()==row['tar_sha256'],n
        with tarfile.open(a) as tar:
            name=n+'/'+n+'_b.mtx'
            if name not in tar.getnames():continue
            item=tar.getmember(name)
            assert item.isfile() and 0<item.size<100_000_000
            data=tar.extractfile(item).read()
            header=data.splitlines()[0].split()
            assert header[-2:]==[b'real',b'general']
            shape=next(l for l in data.splitlines() if l and not l.startswith(b'%')).split()
            assert int(shape[0])==int(row['n']) and 1<=int(shape[1])<=64
            out=dest/(n+'.mtx')
            assert not out.is_symlink()
            out.write_bytes(data)
            print(row['cohort'],n,int(shape[1]),hashlib.sha256(data).hexdigest(),sep='\t',file=f)
