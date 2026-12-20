"""Simulate just the supplied Public100 input. No access to reference outputs."""
from pathlib import Path as P
import os,sys,math
import runpy
spec=runpy.run_path('planlab/compare.py')
u=spec['u']
def select(variant):
    """Construct only the requested option, for an independent CLI run."""
    if variant in ('stock','share','snapshot','kf'):
        return u.variants('cohort1',16)[variant]
    table=u.variants('planO' if '15p'in variant else 'planH',16)
    base=('snapshot' if 'DC'in variant else 'kf')
    if variant.endswith('check'):base='snapshotCheck'if 'DC'in variant else 'checkKF'
    result=table[base]
    extra=result['extra']
    extra.update(H2_COMPILE='1')
    if variant.startswith(('tail','flow')):
        extra.update(H2_STAGE_FIFO='1',H2_STRIDE='0',H2_ORDER='0',H2_WINDOW=('48'if variant.startswith('tail')else '0'))
    if '15p'in variant:extra.update(H2_STENCIL='15')
    return result
def main(d,variant='tail15pDC'):
    assert variant in ('tail15pDC','tail15pDCcheck','tail15p','tail15pcheck','flow15pDC',
                       'tailDC','tailDCcheck','tail','flowDC','HDC','H','snapshot','kf','stock','share')
    n=len(os.sched_getaffinity(0))
    assert n==16 and not P(d).exists()
    u.fast.patch()
    result=u.h.batch(P(d),clients=n,n=100,**select(variant))
    r=result['runs']
    assert len(r)==100
    for i,x in enumerate(r,1):
        assert x['idx']==i and (P(d)/f'test_{i:03d}_tran.out').stat().st_size>0
        if variant in ('stock','share'):continue
        assert x['row']==i
        assert x['checked_points']==x['points'] and x['no_solve']==0
        assert math.isfinite(x['accepted_eta']) and x['accepted_eta']<=1.e-10
    def total(k):return sum(int(z.get(k,0)) for z in r)
    if variant in ('stock','share'):
        print('CONTROL',variant,'outputs=100','ms=%.6f'%result['full_ms'])
        return
    if variant.endswith('check'):
        assert total('schedule_compared')==total('schedule_solve') and total('plan_shadow')==total('plan_hits')
        if '15p'in variant:assert total('state_checked')>0
    if '15p'in variant:
        assert total('state_hits')>0 and total('state_paired')>0 and total('schedule_solve')>0
        print('DEVICE state reuse and paired stamps enabled')
    print('SIMULATED',variant,'outputs=100','ms=%.6f'%result['full_ms'],'max_eta=%.4g'%max(x['accepted_eta']for x in r),
          'checked_points=%d'%total('points'),'clones=%d'%total('share_clone'),'retried=%d'%total('retried'),'cuts=%d'%total('schedule_cuts'))
if __name__=='__main__':main(*sys.argv[1:])
