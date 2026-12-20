"""Archive only completed cases, their exact logs, and build metadata."""
import tarfile,pathlib,json,sys,io,hashlib
p=pathlib.Path
d=p(sys.argv[1])
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz') as z:
    m=(d/'manifest.jsonl').read_bytes()
    m=m[:m.rfind(b'\n')+1]
    t=tarfile.TarInfo((d/'manifest.jsonl').as_posix());t.size=len(m)
    z.addfile(t,io.BytesIO(m))
    for fn in 'src.tgz source.sha256 binaries.sha256 platform.txt build.log refs.build open.build mma.sass libraries pairs.sha256 rhs.tsv'.split():
        if (d/fn).is_file():z.add(d/fn)
    for line in m.splitlines():
        r=json.loads(line)
        path=p(r['log'])
        assert path.parent.parent==d and path.is_file() and not path.is_symlink() and path.suffix=='.log'
        assert hashlib.sha256(path.read_bytes()).hexdigest()==r['sha256']
        z.add(path)
