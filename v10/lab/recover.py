"""Counterfactual reruns for five failed *derived* rows. No Public scores.
Settings change in this diagnostic. The stock simulation and optimized code
receive the same changes. Solver failures still count in the original run.
"""
import sys,os,runpy,hashlib,csv,time,copy,shutil,json,socket
from pathlib import Path as P
sys.path[:0]=[str(P(i).resolve())for i in ('engine','planlab')]
import variation
from expand import load,lib
spec=runpy.run_path('planlab/compare.py')
u=spec['u']
import plan
cases=[(4497650,22),(4798492,87),(5667629,28),(5770682,77),(9682208,90)]
grid={'gear2':('method=gear maxord=2','1e-06'),
      'gear4':('method=gear maxord=2 reltol=1e-4 trtol=1','5e-08'),
      'gear5':('method=gear maxord=2 reltol=1e-5 trtol=1','2e-08'),
      'gear6':('method=gear maxord=2 reltol=1e-6 trtol=1','1e-08'),
      'trap5':('method=trap reltol=1e-5 trtol=1','2e-08'),
      'trap6':('method=trap reltol=1e-6 trtol=1','1e-08')}
def build(d):
    selected=[];provenance=[]
    for k,row in cases:
        sub=d/('local'+str(k))
        item=variation.derive(sub,'local',k)
        a,p,r,z=load(sub)
        selected.append(r[row-1])
        provenance.append(dict(seed=k,index=row,table_sha=item['input_sha']))
    (d/'inputs.json').write_text(json.dumps(provenance))
    return selected
def main(path,keys=','.join(grid)):
    d=P(path);d.mkdir()
    assert len(os.sched_getaffinity(0))==16
    selected=build(d)
    u.fast.patch()
    old=plan.read_table
    results=[]
    for k in keys.split(','):
        opts,cap=grid[k]
        def alter(c):
            a,p,r,z=c
            assert a.count('.tran 1e-09 5e-05 0 1e-06 sweep')==1
            a=a.replace('.tran 1e-09 5e-05 0 1e-06 sweep','.tran 1e-09 5e-05 0 '+cap+' sweep')
            return a,p,selected+[r[0],r[49],r[99]]+r[8:],'\n.options '+opts+'\n'+z
        plan.read_table=lambda data:alter(old(data))
        u.h.c.load=lambda root:alter(load(root))
        opts0=spec['choices']()
        for trial in ['stock','tail15pcheck']:
            params=copy.deepcopy(opts0[trial])
            if 'extra'in params:params['extra']['H2_WINDOW']='8'
            dest=d/(k+'--'+trial)
            start=time.perf_counter_ns()
            try:r=u.h.batch(dest,n=8,clients=8,**params)
            except RuntimeError as err:
                r=None
                print('ABORTED',k,trial,str(err)[:110],flush=True)
            ms=(time.perf_counter_ns()-start)*1e-6
            ready=[(dest/f'test_{j:03d}_tran.out').exists() for j in range(1,9)]
            if r:
                assert len(r['runs'])==8 and all(ready)
                if trial!='stock':
                    for x in r['runs']:
                        assert x['checked_points']==x['points'] and x['accepted_eta']<=1.e-10 and not x['no_solve']
                        assert x['schedule_solve']==x['schedule_compared'] and x['plan_hits']==x['plan_shadow']
            item=dict(mode=k,trial=trial,settings=opts,maxstep=cap,elapsed_ms=ms,valid=bool(r),ready=ready)
            results.append(item)
            (d/'diag.json').write_text(json.dumps(results))
        for j in range(1,9):
            files=[d/(k+'--'+trial)/f'test_{j:03d}_tran.out'for trial in ['stock','tail15pcheck']]
            if all(f.exists()for f in files):assert files[0].read_bytes()==files[1].read_bytes()
        print('DIAGNOSTIC',k,*[sum(x['ready'])for x in results[-2:]],flush=True)
    print('RECOVERY_CHECKED',len(results),flush=True)
if __name__=='__main__':main(*sys.argv[1:])
