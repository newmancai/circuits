"""One standard-library interpreter, one verified executable per request.
The selected client's build digest is verified inside the original call to
hash the executable, before the subprocess is launched. No reference is read.
"""
import os,sys,runpy,contextlib,io,hashlib
from pathlib import Path as P
def main(name,variant='tail15pDC'):
    if not __debug__:raise RuntimeError('do not disable guards')
    with contextlib.redirect_stdout(io.StringIO()):
        ids=runpy.run_path('portable/mask.py')['chosen']
    os.sched_setaffinity(0,set(ids))
    assert sorted(os.sched_getaffinity(0))==sorted(ids)
    sim=runpy.run_path('planlab/simulate.py')
    rel=P(sim['select'](variant)['binpath'])
    path=rel.resolve()
    assert path.is_relative_to(P.cwd())and not rel.is_symlink()
    expected,=[q.split()[0]for q in (rel.parent/'client.sha256').read_text().splitlines()if q.split()[-1]==rel.as_posix()]
    h=sim['u'].h
    previous=h.sha
    verified=False
    def verified_hash(item):
        nonlocal verified
        if item!=path:return previous(item)
        with path.open('rb')as f:
            observed=hashlib.file_digest(f,'sha256').hexdigest()
        if observed!=expected:raise ValueError('executable digest mismatch: '+str(rel))
        verified=True
        return observed
    h.sha=verified_hash;h.c.sha=verified_hash
    sim['main'](name,variant)
    assert verified
    print('VERIFIED_CLIENT',rel,expected)
if __name__=='__main__':main(*sys.argv[1:])
