"""Collect exceptional waveforms and the corresponding input and retry records."""
from pathlib import Path as P
import csv,tarfile,json,sys
def export(out,scans):
    seen=set()
    with tarfile.open(out+'.tgz','x:gz')as archive:
        def add(f):
            if f not in seen:
                assert f.is_file()and not f.is_symlink()
                archive.add(f,arcname=f.as_posix(),recursive=False)
                seen.add(f)
        for s in scans:
            root=P(s)
            m=json.loads((root/'manifest.json').read_bytes())
            for d in sorted(root.glob('*/b00_1')):
                src=P(m.get('existing')or s)/d.parent.name
                with (d/'detail.csv').open()as f:rows=list(csv.DictReader(f))
                assert len(rows)==100
                for r in rows:
                    if not int(r['controls']):continue
                    i=int(r['idx'])
                    f=f'test_{i:03d}'
                    add(d/(f+'_tran.out'))
                    add(d/(f+'.log'))
                    for k in sorted(d.glob(f+'.*.log')):add(k)
                    add(src/'stock'/f'{i:03d}.sp')
                    add(src/'stock'/(f+'.log'))
                    for file in (src/'stock'/(f+'_tran.out'),src/'stock'/(f+'.timeout')):
                        if file.exists():add(file)
    print(out,len(seen),P(out+'.tgz').stat().st_size)
if __name__=='__main__':export(sys.argv[1],sys.argv[2:])
