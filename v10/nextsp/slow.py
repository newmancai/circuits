"""Recheck individually timed-out original rows without changing any options.
Diagnostic only. No per-table timing is inferred from the individual runs."""
from measure import *
from rescue_lab import ThreadPoolExecutor,runone
def one(x):
    folder,table,i,source,seconds,original=x
    where=folder/(table.name+'_'+str(i));where.mkdir()
    t=runone(('-',where,original/f'{i:03d}.sp','stock',seconds))
    t.update(table=table.name,idx=i,source=source)
    if not t['status']:
        candidate=table/'b00_1'/f'test_{i:03d}_tran.out'
        if candidate.exists():t['exact']=int((where/'stock'/'wave.out').read_bytes()==candidate.read_bytes())
    print(t['table'],i,t['status'],t['work'],t['wall_ms'],t['exact'],flush=True)
    return t
def main(out,seconds,*scans):
    folder=P(out);folder.mkdir()
    jobs=[]
    for s in scans:
        if s.startswith('retry='):
            import csv
            previous=P(s.split('=',1)[1])
            with (previous/'runs.csv').open()as f:old=list(csv.DictReader(f))
            for row in old:
                if row['status']!='124':continue
                source=row['source']
                table=P(source)/row['table']
                i=int(row['idx'])
                manifest=json.loads((P(source)/'manifest.json').read_bytes())
                original=P(manifest.get('existing')or source)/table.name/'stock'
                assert (original/f'{i:03d}.sp').read_bytes()==(previous/row['case']/'stock'/'deck.sp').read_bytes()
                jobs.append((folder,table,i,source,int(seconds),original))
            continue
        manifest=json.loads((P(s)/'manifest.json').read_bytes())
        for f in sorted(P(s).glob('*/input.json')):
            inputs=json.loads(f.read_bytes())
            for i in inputs.get('timeouts',[]):
                original=P(manifest.get('existing')or s)/f.parent.name/'stock'
                assert (original/f'{i:03d}.sp').is_file()
                jobs.append((folder,f.parent,int(i),s,int(seconds),original))
    print('slow cases',len(jobs),flush=True)
    with ThreadPoolExecutor(max_workers=min(16,len(os.sched_getaffinity(0))))as group:
        result=list(group.map(one,jobs))
    if not result:raise RuntimeError('no timeout rows')
    save(folder/'runs.csv',result)
    print('SLOW_DONE',len(result),flush=True)
if __name__=='__main__':main(*sys.argv[1:])
