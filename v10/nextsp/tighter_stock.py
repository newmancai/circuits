"""Untouched NGSPICE at a user-specified local truncation error setting.
The maximum step and every electrical parameter stay exactly as supplied."""
from measure import *
from rescue_lab import runone,ThreadPoolExecutor,flags,caps
def main(out,base):
    root=P(out);root.mkdir()
    orig=P(base)/'stock'
    todo=[]
    for k in (1,2):
        name='lte'+str(k)
        flags[name]='trtol='+str(k)
        caps[name]='1e-06'
    for i in range(1,101):
        d=root/f'sample{i:03d}';d.mkdir()
        source=orig/f'{i:03d}.sp'
        assert source.is_file()
        for k in (1,2):
            todo.append(('-',d,source,'lte'+str(k),30))
    with ThreadPoolExecutor(max_workers=min(len(os.sched_getaffinity(0)),16))as pool:
        q=list(pool.map(runone,todo))
    assert all(int(v['status'])==0 for v in q)
    save(root/'controls.csv',q)
    for k in (1,2):
        sig=sha(''.join(r['sha']for r in q if r['mode']=='lte'+str(k)).encode())
        equal=[r['arm'] for r in load(P(base)/'runs.csv') if r['signature']==sig and int(r['trial'])<0]
        print('NGSPICE',k,sig,equal)
if __name__=='__main__':main(*sys.argv[1:])
