"""Bundle original runs with the comparison files for the same inputs.
Includes waveform data only on successful termination. No retries here."""
import pathlib,csv,tarfile,sys
P=pathlib.Path
def main(name):
    root=P(name)
    with (root/'runs.csv').open()as f:rows=list(csv.DictReader(f))
    with tarfile.open(root.with_suffix('.tgz'),'x:gz')as archive:
        seen=set()
        def add(f):
            if f in seen:return
            seen.add(f)
            assert f.is_file()and not f.is_symlink()
            archive.add(f,arcname=f.as_posix(),recursive=False)
        add(root/'runs.csv')
        add(P(name+'.log'))
        for r in rows:
            d=root/r['case']/'stock'
            add(d/'run.log');add(d/'deck.sp')
            prefix=P(r['source'])/r['table']
            add(prefix/'input.json')
            if r['status']=='0':
                add(d/'wave.out')
                for scene in [r['source']]+(['rBound']if r['source']=='rReserve'else []):
                    b=P(scene)/r['table']/'b00_1'
                    add(b/('test_%03d_tran.out'%int(r['idx'])))
                    add(b/'detail.csv')
    print(root,len(rows),root.with_suffix('.tgz').stat().st_size)
if __name__=='__main__':main(*sys.argv[1:])
