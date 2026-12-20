"""Derive both structural inputs from the first netlist case, independently of golden files."""
from pathlib import Path as P
import runpy
spec=runpy.run_path('planlab/compare.py')
u=spec['u']
from layouts import decode
from collections import Counter
import sys,os,time,math,json,struct,hashlib
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main(d):
    d=P(d);d.mkdir()
    u.fast.patch()
    start=time.perf_counter_ns()
    a=u.h.batch(d/'first',n=1,clients=1,**u.variants('capture',16)['kf'])
    x,=a['runs']
    assert x['idx']==1 and x['checked_points']==x['points'] and x['accepted_eta']<=1.e-10
    b=(d/'first'/('bias_%d.bin'%x['share_stream'])).read_bytes()
    n,p,k=struct.unpack_from('<3i',b)
    assert (n,p,k)==(46,48,238)
    def field(i,j):return b[12+8*(k*i+j):20+8*(k*i+j)]
    constants={}
    for j in range(k):
        base=field(0,j)
        v=struct.unpack('<d',base)[0]
        if math.isfinite(v)and all(field(i,j)==base for i in range(1,n)):
            constants[str(j)]=v
    raw=(d/'first'/('layout_%d.bin'%x['schedule_pid'])).read_bytes()
    w=Counter();templates={}
    for _,_,key,_,t,hits in decode(raw,int(x['plan_calls'])):
        templates[key]=t
        w[key]+=hits
    assert sum(w.values())==int(x['plan_calls'])>0
    selected=[templates[k]for k,_ in w.most_common()]
    c=d/'calibration.json';t=d/'templates.json'
    c.write_text(json.dumps(constants,indent=1)+'\n')
    t.write_text(json.dumps(selected,separators=(',',':'))+'\n')
    cost=(time.perf_counter_ns()-start)*1.e-6
    reference=json.loads(P('fieldlab/calibration.json').read_bytes())
    assert constants.keys()==reference.keys()and all(struct.pack('<d',v)==struct.pack('<d',reference[k]) for k,v in constants.items())
    assert selected==json.loads(P('planlab/templates.json').read_bytes())
    classes=runpy.run_path('polar/generate.py')['derive'](b)
    assert classes==json.loads(P('polar/classes.json').read_bytes())
    (d/'classes.json').write_text(json.dumps(classes,indent=1)+'\n')
    print('OPTIONAL_CLASSES_MATCH',len(classes))
    r=dict(derived_ms=cost,sim_ms=a['full_ms'],rows_simulated=1,constants=len(constants),
           layouts=len(selected),calls=sum(w.values()),constant_sha=sha(c),template_sha=sha(t))
    print('CALIBRATION_MATCH',r)
    (d/'derivation.json').write_text(json.dumps(r,indent=2))
if __name__=='__main__':main(sys.argv[1])
