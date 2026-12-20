"""Structured transient-only branch generation from the checked v4.5 source.
The caller checks every predicate and falls back to native load on mismatch.
The ISPC call is one vector of eight actual devices at the same integration
stage. It never executes convergence logic or changes integration history.
"""
from pathlib import Path as P
import re,sys,json
d=P(sys.argv[1])
layout=json.loads((d/'layout.json').read_text())
source=(d/'model.cuh').read_text()
def between(a,b):
 k=source.index(a);return source[k:source.index(b,k)]
def prepare(b):
 # Both supplied model cards share these control-flow flags. No voltages,
 # instance parameters, physical constants or answers are compiled into code.
 for k,v in flags.items():b=b.replace(f'F({k})',f'({v}.0)')
 return b
flags={20:0,35:0,36:0,37:0,39:0,80:2,83:2,85:1,86:1,89:0,95:0,96:0,115:0}
(d/'guard.inc').write_text('\n'.join(f'if(K[{i}*H2T]!={v}.){{if(debug)fprintf(stderr,"unsupported {i}=%g\\n",K[{i}*H2T]);return 0;}}'for i,v in flags.items()))
b=(d/'body.inc').read_text()
point='-(xfact * (S2(27)));'
assert b.count(point)==1
keys='vds vgs vges vgms vbs vdbs vsbs vses vdes'.split()
assert len(layout['old'])==11
b=b.replace(point,point+'\n if(cfg.version){'+''.join(f'{name}+=V({11+i});'for i,name in enumerate(keys))+'}')
wire=(d/'wire.h').read_text().replace('H2V=11,','H2V=20,')
(d/'wire.h').write_text(wire)
(d/'guide.inc').write_text('\n'.join(f'D[(H2M+3*H2S+{11+i})*H2T]=sweepOffset[here->BSIM4v5{name}];'for i,name in enumerate(keys)))
# Supported: pure transient with order 1 or 2, no DC curve or small signal.
for key in ['goto line755;','goto line1000;','goto finished;','line1000:','finished:','line900:']:
 assert b.count(key)==1
 b=b.replace(key,';')
b=b.replace('goto line850;',';')
# Guard CKTbypass==0. The limiting branch lives inside an outer else.
# Do not span that block: initial mode also needs the full charge path.
b=b.replace('line755:','')
b=b.replace('if (ByPass) goto line860;','')
b=b[:b.index('goto line860;')]+'\n'+b.split('line860:')[1]
assert 'goto'not in b
b=prepare(b)
b=b.replace('cfg.CKTbypass','0')
# The original integration helper receives cap=0 for all MOS terms.
# Its success path is inlined for the supported transient methods.
def integrate(m):
 k=int(m[1])
 return ('{S0(%d) = (cfg.CKTorder==1 ? cfg.ag[0]*S0(%d) + cfg.ag[1]*S1(%d) : -S1(%d)*cfg.ag[1]+cfg.ag[0]*(S0(%d)-S1(%d)));ceq=S0(%d)-cfg.ag[0]*S0(%d);geq=0.;}'%(k+1,k,k,k+1,k,k,k+1,k))
b,num=re.subn(r'error\s*=\s*bsIntegrate\(cfg,D,&geq,\s*&ceq,\s*0\.0,\s*(\d+)\);\s*if\s*\(error\)\s*return\(error\);',integrate,b)
assert num==8 and 'return('not in b,num
# Create a matching scalar and CUDA version for differential testing.
prefix=source[:source.index('    switch(cfg.CKTintegrateMethod)')]
prefix=prefix[:prefix.index('__device__ inline int bsIntegrate')]
body=' int noncon=0;\n'+b+'\n W(H2W)=noncon;\n'
device=prefix+'''__device__ __forceinline__ void evalMos(H2Mos cfg,const double * __restrict__ K,double * __restrict__ D,double * __restrict__ R) {
'''+body+'}\n'
(d/'step.cuh').write_text(device)
scalar=device.replace('#include <cuda_runtime.h>','').replace('#include <cmath>','#include <math.h>').replace('__device__ ','').replace('__forceinline__ void evalMos','void h2scalar')
(d/'scalar.c').write_text('#include <stddef.h>\n'+scalar)
wire=(d/'wire.h').read_text()
defs='struct H2Mos {'+wire.split('typedef struct {')[1].split('} H2Mos;')[0]+'};\n'
defs+=wire[wire.index('enum '):wire.index('static inline size_t')]
defs=defs.replace('enum { H2T','enum Dimension { H2T').replace('enum { H2IN','enum Extent { H2IN')
v=prefix[:prefix.index('#include <cuda_runtime.h>')]+defs+prefix[prefix.index('#define MAX(a,b)'):]
v=v.replace('__device__ inline','static inline')
v=v.replace('int *icheck','varying int * uniform icheck').replace('double *Vgs_eff','varying double * uniform Vgs_eff').replace('double *dVgs_eff_dVg','varying double * uniform dVgs_eff_dVg')
v=v.replace('[(k)*H2T]', '[(k)*8+programIndex]')
v+='''export void batch8(uniform H2Mos * uniform info, uniform const double K[], uniform double D[], uniform double R[]){
 uniform H2Mos cfg=*info;
'''+body+'}\n'
v=re.sub(r'/\*[\s\S]*?\*/','',v)
v=v.replace('fabs(','abs(').replace('0x10000l','0x10000')
# Unsuffixed literals are float in ISPC. Make all source doubles explicit.
v=re.sub(r'(?<![.\w])((?:\d+\.\d*|\.\d+)(?:[Ee][-+]?\d+)?|\d+[eE][-+]?\d+)(?![\w.])',r'\1d',v)
(d/'batch.ispc').write_text(v)
print('vector generated',len(v),num,'integrations')
