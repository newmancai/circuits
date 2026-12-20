"""Run the supplied Public100 checker once per distinct method output."""
from measure import *
import check_waves
def main(path):
    d=P(path);q=load(d/'runs.csv');assert q[0]['key']=='strict-cpu'
    dst=d/'graded';dst.mkdir()
    ans=[];seen=set();sigs={}
    for r in q:
        loc=d/r['folder']/'b0000'
        k=r['math']
        sig=sha(''.join(sha((loc/f'test_{i:03d}_tran.out').read_bytes())for i in range(1,101)).encode())
        assert r['signature']==sha(sig.encode())
        assert sig==sigs.setdefault(k,sig)
        if sig in seen:continue
        seen.add(sig)
        v=check_waves.run(P('.'),loc.as_posix(),P('publicsrc/task2'),(d/'r0000/b0000').as_posix(),dst/k,cores=10)
        assert v['signature']==sig
        ans.append(dict(model=k,run=r['folder'],**v))
    save(dst/'index.csv',ans)
    print('JOINT_CHECKED',len(ans))
if __name__=='__main__':main(sys.argv[1])
