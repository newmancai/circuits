"""Confirm the native path consumes fresh numbers and rejects changed templates."""
from pathlib import Path as P
import os,sys,time,csv,subprocess as sp,json,hashlib,shutil,socket
sys.path.insert(0,str(P('engine').resolve()))
import variation
from expand import lib
import runpy
pkg=runpy.run_path('native/compare.py')
results,u,h=pkg['results'],pkg['u'],pkg['h']
import plan
def main(out):
    d=P(out);d.mkdir()
    assert len(os.sched_getaffinity(0))==16
    u.fast.patch()
    groups=[('permute',3066744),('local',1260705),('local',1298780),('mix',1201161),('mix',2997992),('clone25',3066744),('clone50',3066744),('clone66',3066744)]
    actions=[];exe='single_cpu/simulate'
    for i,(mode,seed)in enumerate(groups):
        sub=d/(mode+str(seed));sub.mkdir()
        opt=sub/'table'
        info=variation.derive(opt,mode,seed)
        assert not (opt/'golden').exists()
        control=h.batch(sub/'stock',clients=16,n=100,root=opt,**u.variants('cohort1',16)['stock'])
        k=out+'_'+str(i)
        args=[exe,k,str(opt)]+(['check']if i%2 else [])
        sp.run(args,check=True)
        dest=sub/'native';P(k).rename(dest)
        # Compare all 9200 parsed values and the exact instantiated template.
        witness=sub/'parse';witness.mkdir()
        plan.prepare(opt,witness)
        for name in ('001.sp',lib,'input.plan'):assert (witness/name).read_bytes()==(dest/name).read_bytes()
        r=results(dest)
        for j in range(1,101):
            name=f'test_{j:03d}_tran.out'
            assert (sub/'stock'/name).read_bytes()==(dest/name).read_bytes()
        actions.append(dict(kind=mode,seed=seed,input_sha=info['input_sha'],exact=100,plan=r['plan'],check=i%2,host=socket.gethostname()))
    invalid=[]
    base=P('publicsrc/task2')
    text=(base/'public100.sp').read_text()
    lo=text.index('\n',text.index('.data ps\n')+9)+1
    end=text.index('\n',lo)
    head,*other=text[lo:end].split()
    for name,replace in [
      ('missing_row',text[:lo]+text[end+1:]),('invalid_number',text[:lo]+'nan '+' '.join(other)+text[end:]),
      ('extra_field',text[:end]+' 3'+text[end:]),('different_tran',text.replace('5e-05 0 1e-06 sweep','5e-05 0 1e-07 sweep')),
      ('different_outputs',text.replace('.print tran v(v_out) v(v_inp)','.print tran v(v_inp) v(v_out)')),
      ('different_model',text)]:
        trial=d/name;trial.mkdir()
        (trial/'public100.sp').write_text(replace)
        (trial/lib).write_bytes((base/lib).read_bytes()+(b'\n* different\n'if name=='different_model'else b''))
        dst=out+'_'+name
        p=sp.run([exe,dst,str(trial)],stdout=sp.PIPE,stderr=sp.STDOUT)
        assert p.returncode!=0 and not list(P(dst).glob('*_tran.out')) and b'Simulation failed:'in p.stdout
        if P(dst).is_dir():P(dst).rename(trial/'output')
        invalid.append(dict(test=name,code=p.returncode,error=p.stdout.decode().strip()))
    (d/'tested.json').write_text(json.dumps(dict(success=actions,invalid=invalid),indent=1))
    print('FRESH_ROWS_OK',len(groups)*100,'rejections',len(invalid))
if __name__=='__main__':main(sys.argv[1])
