"""Recompute V2 measures from the lab evidence in a *new* directory.
Run python3 -B lab/rebuild.py new_folder, plus optional 'deep' for mask and
bias histograms. Requires NumPy. Does not execute or unpack tar members.
"""
from pathlib import Path as P
import sys,subprocess as sp,os,hashlib,re,shutil,csv
sys.path.insert(0,str(P('evidence').resolve()))
import importlib.util
spec=importlib.util.spec_from_file_location('common_audit','evidence/rebuild.py')
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
def main(dest='audit_lab',level='all'):
    assert __debug__ and level in ('all','deep')
    assert re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]*',dest)
    d=P(dest)
    files=[]
    for line in P('EVIDENCE-lab.sha256').read_text().splitlines():
        h,name=line.split('  ',1)
        assert (re.fullmatch(r'g001[01]-[a-zA-Z0-9_.-]+\.tgz',name)or name=='EVIDENCE-lab.csv')
        p=P(name)
        assert not p.is_symlink() and a.digest(p)==h,name
        if name.endswith('.tgz'):files.append(p)
    print('Evidence checks OK',len(files),'archives',flush=True)
    d.mkdir();(d/'proof').mkdir()
    for f in files:a.stage(f,d)
    for root in 'sweep live evidence cpusuite stages traffic arrival fieldlab packet lanes planlab stencil polar lab x2src native front'.split():
        for p in P(root).iterdir():
            if p.is_file()and p.suffix in {'.py','.csv','.json','.h','.cpp','.sh','.inc'}:a.stage(p,d)
    for t in ('task1','task2'):
        src=P('publicsrc')/t;index=src/'SHA256SUMS'
        for s in index.read_text().splitlines():
            h,r=s.split(None,1)
            assert not P(r).is_absolute()and '..'not in P(r).parts and a.digest(src/r)==h
            a.stage(src/r,d)
        a.stage(index,d)
    for name in ('release9','release_process','public_process'):a.stage(P('proof',name+'.csv'),d)
    def run(script,*args):
        print('Recompute',script,*args,flush=True)
        with (d/'audit.log').open('ab')as log:
            sp.run([sys.executable,'-B',script,*args],cwd=d,stdout=log,check=True)
    def compare(name,keys,fields):a.check(d,name,keys,fields)
    run('cpusuite/audit.py')
    run('cpusuite/paired_audit.py')
    run('lab/lifetime.py')
    compare('lab_cost_crossings','case','single_from any_card_from hot hot_cpu')
    compare('cpu_more_public','case','best_io name_io best_proxy name_proxy single_vs_io')
    compare('cpu_pair_summary','case method','reference ok saved io_ms ref_io_ms io_ratio factor_ms solve_ms wins')
    for k in ('pblind','pstage','pstencil','preuse'):
        run('planlab/verify_stress.py',k)
        compare('plan_'+k+'_summary','kind method','n exact_g0010 exact_g0011 full_ms max_eta valid_timing_batches')
    run('stages/failures.py')
    run('lab/recover_audit.py')
    run('planlab/check_quality.py')
    compare('lab_recovery_runs','host variant method case idx','points wave iters batch_ms')
    compare('quality_qtrial_summary','host method','timed incomplete full_ms n exact native uniform both max_mae max_uniform')
    run('fieldlab/audit.py')
    run('planlab/audit.py')
    run('stencil/report.py')
    run('arrival/audit.py')
    run('traffic/audit.py')
    run('traffic/audit.py','delay')
    run('lab/width.py')
    run('lab/collect.py')
    run('lab/native_audit.py')
    compare('lab_native_summary','experiment','n outer_ms full_ms outside_ms')
    compare('lab_native_inputs','host mode seed','exact digest plan')
    run('stages/audit.py')
    compare('lab_launch_summary','experiment','outer_ms outside_ms full_ms ratio')
    compare('lab_shell_summary','variant','paired_save wins simulate_outer_ms quick_outer_ms')
    compare('lab_state_counts','host tag trial','state_hits state_checked state_paired schedule_ok schedule_solve')
    compare('lab_clean','host test','hash build_ms derived_ms full_ms exact')
    compare('lab_native','host choice phase','input_ir worker_sha zmm_sites instructions stack_frame')
    compare('stage_effects','test reference candidate','paired_blocks wins median_delta_ms p025_ms p975_ms')
    for name in ('arrival','traffic','latency'):
        compare(name+'_summary','tag experiment','reps full_ms drain_ms response_ms_p99 native_exact official')
    for file in sorted((d/'proof').glob('ng_*_summary.csv')):
        compare(file.stem,'tag experiment','reps full_ms native_exact official native_lt_1mv native_uniform_lt_1mv archive_lt_1mv')
    if level=='deep':
        run('fieldlab/summary.py','g0010-bias0.tgz')
        run('fieldlab/summary.py','g0010-bias0.tgz','--dedup')
        run('lanes/optimize.py','g0010-ltrace.tgz')
        for k in ('reuse','distinct'):
            compare('field_'+k,'phase key','events extra_other_case remaining_unique')
        compare('lanes_counts','case layout phase site','events active packets full')
    print('LAB_REBUILT',d,flush=True)
if __name__=='__main__':main(*sys.argv[1:])
