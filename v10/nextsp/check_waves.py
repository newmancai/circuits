"""Replay a supplied verifier on captured Public100 files, never in the solver.
Use from the root of the project. All byte comparisons are across complete files.
Only extract expected file *contents*, never unpack archive-provided paths."""
from pathlib import Path as P
import argparse,concurrent.futures,csv,hashlib,io,json,statistics as st,sys,tarfile,tempfile
sys.path.insert(0,str(P('sweep').resolve()))
import waves
def digest(b):return hashlib.sha256(b).hexdigest()
def one(ms):
    i,b,y,base,ref,work=ms
    f=work/f'test_{i:03d}_tran.out'
    f.write_bytes(b)
    a=waves.verify(i,f,base)
    def short(x):
        return dict(mae=x['mae'],uniform_mae=x['uniform_mae'],corr=x['corr'],uniform_corr=x['uniform_corr'],
                    peak=x['peak'],grid=int(x['mae']<.001 and x['corr']>.9),
                    uniform=int(x['uniform_mae']<.001 and x['uniform_corr']>.9))
    row=dict(row=i,sha=digest(b),stock_sha=digest(y),exact=int(b==y),
             script=int(a['official']),archive_points=a['golden_points'],points=a['points'],**short(a))
    row.update({'stock_'+k:v for k,v in short(waves.metrics(y,b)).items()})
    return row,a['log']
def readsrc(source):
    if source.is_dir():
        def get(n):return (source/n).read_bytes()
    else:
        with tarfile.open(source)as z:
            data={m.name:z.extractfile(m).read()for m in z if m.isfile()and m.name.endswith('_tran.out')}
        def get(n):return data[n]
    return get
def run(src,prefix,root,stock,out,cores=4):
    load=readsrc(src)
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=out)as d:
        def jobs():
            for i in range(1,101):
                n=f'test_{i:03d}_tran.out'
                yield (i,load(prefix+'/'+n),load(stock+'/'+n),root,None,P(d))
        with concurrent.futures.ThreadPoolExecutor(max_workers=cores)as pool:items=list(pool.map(one,jobs()))
    rows,logs=zip(*items)
    with (out/'verification.csv').open('w',newline='',encoding='utf8')as f:
        w=csv.DictWriter(f,rows[0].keys());w.writeheader();w.writerows(rows)
    (out/'script.log').write_text('\n'.join(f'{i}\n{msg}'for i,msg in enumerate(logs,1)),encoding='utf8')
    m=dict(source=src.name,batch=prefix,stock=stock,script_sha=digest((root/'scripts/verify_waveform.py').read_bytes()),
           signature=digest(''.join(t['sha']for t in rows).encode()),**{k:sum(t[k]for t in rows)
           for k in ('script','grid','uniform','stock_grid','stock_uniform','exact')},
           **{k+'_median':st.median(t[k]for t in rows)for k in ('mae','uniform_mae','archive_points','points')})
    (out/'summary.json').write_text(json.dumps(m,indent=2),encoding='utf8')
    print(src.name,prefix,m['script'],m['grid'],m['uniform'],m['exact'],m['mae_median'],m['uniform_mae_median'])
    return m
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=P,help='folder or tar file')
    p.add_argument('prefix',help='output folder inside source, e.g. results/stock')
    p.add_argument('stock',help='stock output folder inside source')
    p.add_argument('output',type=P)
    p.add_argument('--root',type=P,default=P('publicsrc/task2'))
    a=p.parse_args()
    run(a.source,a.prefix,a.root,a.stock,a.output)
