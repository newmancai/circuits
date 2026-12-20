"""Project the serial ngspice 47 BSIM4v7 routine to independent FP64 lanes.

The CPU still owns time integration history. Every call reloads the three
history vectors, old potentials and any device property written by Load.
The GPU produces updates in private stamp slots. The host commits slots in
the original (model, instance, source statement) order, including aliases.
"""
import sys,re,hashlib,tarfile
from pathlib import Path as P
out=P(sys.argv[1])
out.mkdir(exist_ok=True)
z=tarfile.open('archives/ngspice-47.tar.gz')
def extract(p):return z.extractfile('ngspice-47/src/'+p).read().decode('latin1').replace('\r\n','\n')
base='spicelib/devices/'
ref=extract(base+'bsim4v7/b4v7ld.c')
df=extract(base+'bsim4v7/bsim4v7def.h')
support=extract(base+'devsup.c')
ckt=extract('include/ngspice/cktdefs.h')
nin=extract('maths/ni/niinteg.c')
constants=extract('include/ngspice/const.h')
def strip(s):return re.sub(r'/\*[\s\S]*?\*/|//[^\n]*','',s)
def between(s,a,b):
 start=s.index(a)
 return s[start:s.index(b,start)]
def unique(seq):return list(dict.fromkeys(seq))
def choose_serial(t):
 out=[];prev=[True]
 for line in t.splitlines(True):
  tag=re.match(r'^\s*#(ifn?def|else|endif)\b\s*(\w*)',line)
  if tag:
   instr,sym=tag.groups()
   if instr=='else':prev[-1]=not prev[-1]
   elif instr=='endif':prev.pop()
   else:
    assert sym in ('USE_OMP','NEWCONV','NOBYPASS','PREDICTOR'),(sym,line)
    prev.append(instr=='ifndef')
  elif all(prev):out.append(line)
 assert len(prev)==1
 return ''.join(out)
def stamp_expr(match):
 name=match[1]
 dest.append(name)
 # Stamps start at +0 and have unique slots, even if addresses coincide.
 return 'W('+str(len(dest)-1)+')'
def state_expr(match):
 level,num=match[1],states[match[2]]
 return f'S{level}({num})'
def old_expr(match):
 name=match[1]
 if name not in old:old.append(name)
 return 'V('+str(old.index(name))+')'
states={name:int(idx) for name,idx in re.findall(r'^#define\s+(BSIM4v7\w+)\s+BSIM4v7states\+\s*(\d+)',df,re.M)}
assert len(states)==29
decl=strip(between(ref,'double ceqgstot,','struct bsim4SizeDependParam *pParam;'))
decl+=strip(between(ref,'int ByPass,','\n#ifndef USE_OMP\nfor ('))
body=strip(between(ref,'          Check = Check1 = Check2 = 1;','\n#ifndef USE_OMP\n     }'))
body=choose_serial(decl+body)
assert body.count('pParam = here->pParam;')==1
body=body.replace('pParam = here->pParam;','')
body=body.replace('switch(model->BSIM4v7dioMod)','switch((int)model->BSIM4v7dioMod)')
body=body.replace('CONSTvt0','cfg.vt0')
body=body.replace('ckt->CKTnoncon++','noncon++')
for k in 'CKTdeltaOld[1] CKTag[0] CKTreltol CKTabstol CKTvoltTol CKTmode CKTtemp CKTdelta CKTgmin CKTbypass'.split():
 body=body.replace('ckt->'+k,'cfg.'+{'CKTdeltaOld[1]':'prev','CKTag[0]':'ag[0]'}.get(k,k))
dest=[];old=[]
body=re.sub(r'\*\(\s*((?:ckt->CKTrhs\s*\+\s*here->\w+)|(?:here->\w+Ptr))\s*\)',stamp_expr,body)
body=re.sub(r'\*\(\s*ckt->CKTrhsOld\s*\+\s*here->(\w+)\s*\)',old_expr,body)
body=re.sub(r'\*\(\s*ckt->CKTstate([012])\s*\+\s*here->(\w+)\s*\)',state_expr,body)
assert 'ckt->' not in body,[l for l in body.splitlines() if 'ckt->'in l][:8]
assert 'Ptr' not in body
def integrator(m):return 'bsIntegrate(cfg,D,'+m[1]+str(states[m[2]])+')'
body,nsubs=re.subn(r'NIintegrate\(ckt,\s*(&geq,\s*&ceq,\s*0\.0,\s*)here->(\w+)\)',integrator,body)
assert nsubs==8 and 'NIintegrate'not in body
mut=sorted(set(re.findall(r'(here->\w+)\s*[-+*/]?=(?!=)',body)))
assert not any(s.split('->')[1] in states for s in mut)
allrefs=sorted(set(re.findall(r'\b(?:here|pParam|model)->\w+',body)))
assert not set('here->'+s for s in states).intersection(allrefs)
fixed=[f for f in allrefs if f not in mut]
assert not re.search(r'(?<!&)&\s*(here|model|pParam)->',body)
body=re.sub(r'\b(?:here|model|pParam)->\w+',lambda m:'Y('+str(mut.index(m[0]))+')' if m[0] in mut else 'F('+str(fixed.index(m[0]))+')',body)
assert '->'not in body and len(dest)>60
# Helpers and constants come verbatim from the same checked archive.
modes='\n'.join(l for l in ckt.splitlines()if re.match(r'^#define (MODE\w+|TRAPEZOIDAL|GEAR)\s+',l))
charge=next(l for l in constants.splitlines()if l.startswith('#define CHARGE '))
sup=between(support,'double\nDEVlimvds','/* DEVlimitlog(')
sup=sup.replace('double\nDEV','__device__ inline double\nDEV')
poly=between(ref,'int BSIM4v7polyDepletion(\n','\n#ifdef USE_OMP\nvoid BSIM4v7LoadRhsMat')
integ=strip(between(nin,'    switch(ckt->CKTintegrateMethod)','    return(OK);'))
integ=integ.replace('ckt->CKTstate0[ccap]','S0(qcap+1)').replace('ckt->CKTstate1[ccap]','S1(qcap+1)')
integ=re.sub(r'ckt->CKTstate([0-6])\[qcap\]',lambda m:'S'+m[1]+'(qcap)',integ)
integ=integ[:integ.index('            errMsg =')]+'            return 1;\n        }\n        break;\n    default: return 2;\n    }\n'+integ[integ.index('    *ceq ='):]
integ=integ.replace('ckt->CKTag','cfg.ag').replace('ckt->CKT','cfg.CKT')
head=ref[:ref.index('#include')]
common=head+'''/* Adapted for local FP64 accelerator experiments. Source: ngspice-47. */
#pragma once
#include <stdint.h>
typedef struct {
 int count, padded, CKTmode, CKTbypass, CKTintegrateMethod, CKTorder, bad, version;
 double prev, ag[2], vt0, CKTreltol, CKTabstol, CKTvoltTol, CKTtemp, CKTdelta, CKTgmin;
} H2Mos;
'''
common+=f'enum {{ H2T=8, H2P={len(fixed)}, H2M={len(mut)}, H2V={len(old)}, H2W={len(dest)}, H2S=29 }};\n'
common+=r'''
enum { H2IN=H2M+3*H2S+H2V, H2OUT=H2W+1, H2KEEP=H2M+2*H2S };
static inline size_t h2bytes(const H2Mos *q){
 return 256+(size_t)q->padded*(H2P+H2IN+H2OUT)*sizeof(double);
}
#define H2BASE(idx,fields) (((idx)/H2T)*(fields)*H2T+(idx)%H2T)
'''
(out/'wire.h').write_text(common)
prelude=head+r'''
/* Based on ngspice-47. Support and integration routines copyright
 * Regents of the University of California. See archive for notices. */
#include <cuda_runtime.h>
#include <cmath>
#include "wire.h"
#define MAX(a,b) ((a)>(b)?(a):(b))
#define MIN(a,b) ((a)<(b)?(a):(b))
'''+modes+'\n'+charge+'\n'+between(ref,'#define MAX_EXPL','#ifdef USE_OMP')+'\n'+sup+'\n__device__ inline '+poly
prelude+=r'''
#define Y(k) (D[(k)*H2T])
#define F(k) (K[(k)*H2T])
#define W(k) (R[(k)*H2T])
#define S0(k) Y(H2M+(k))
#define S1(k) Y(H2M+H2S+(k))
#define S2(k) Y(H2M+2*H2S+(k))
#define V(k) Y(H2M+3*H2S+(k))
__device__ inline int bsIntegrate(const H2Mos cfg,double* D,double *geq,double *ceq,double cap,int qcap){
'''+integ+r'''
 return 0;
}
__device__ __forceinline__ int oneTransistor(H2Mos cfg,const double* __restrict__ K,double* __restrict__ D,double* __restrict__ R){
 int noncon=0;
'''+body+r'''
 W(H2W)=noncon;
 return 0;
}
__global__ void mosEvaluate(H2Mos cfg,const double* K,double* D,double* R,int *failed){
 int i=blockIdx.x*blockDim.x+threadIdx.x;
 if(i>=cfg.count)return;
 int error=oneTransistor(cfg,K+H2BASE(i,H2P),D+H2BASE(i,H2IN),R+H2BASE(i,H2OUT));
 if(error)atomicExch(failed,error);
}
'''
(out/'model.cuh').write_text(prelude)
# Convert values by name through ngspice types, never by copying C structures.
def lines(outname,rows): (out/outname).write_text('\n'.join(rows)+'\n')
lines('read-fixed.inc',[f'K[{i}*H2T]={x};' for i,x in enumerate(fixed)])
lines('read-values.inc',[f'D[{i}*H2T]={x};' for i,x in enumerate(mut)]+[f'D[(H2M+3*H2S+{i})*H2T]=ckt->CKTrhsOld[here->{x}];'for i,x in enumerate(old)])
lines('commit-values.inc',[f'{x}=D[{i}*H2T];'for i,x in enumerate(mut)])
lines('commit-stamps.inc',[f'if(R[{i}*H2T]!=0.)*({x})+=R[{i}*H2T];'for i,x in enumerate(dest)])
print('projection',len(fixed),'fixed',len(mut),'updated',len(old),'node voltages',len(dest),'stamp positions')
