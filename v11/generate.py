"""Generate the BSIM4.7 intrinsic DC + charge region from the verified 47 archive.
Never send pointers, matrix locations or circuit state arrays to another process.
"""
from pathlib import Path
import re
import shutil
import sys
w=Path('work').resolve()
src=w/'ngspice-47/src'
target=src/'spicelib/devices/bsim4v7/b4v7ld.c'
d=(w/'b4v7ld.orig').read_text().splitlines()
def lines(a,b):
    return '\n'.join(d[a-1:b])+'\n'
def strip(s):
    return re.sub(r'/\*.*?\*/|//[^\n]*','',s,flags=re.S)
body=strip(lines(1004,3832))
assert 'if (vds >= 0.0)' in body and body.count('goto finished;')==1
assert set(re.findall(r'ckt->(\w+)',body))=={'CKTtemp'}
written=set(re.findall(r'here->(\w+)\s*[-+/*]?=(?!=)',body))
assert len(written)==99
def name(o,f):
    return o[0]+'_'+f.removeprefix('BSIM4v7')
params=[]
for obj in ('model','pParam','here','ckt'):
    f=set(re.findall(obj+r'->(\w+)',body))
    for k in sorted(f):
        if obj=='here' and k in written:
            assert re.match('here->'+k+r'\s*=(?!=)',body[body.index('here->'+k):])
            continue
        params.append((obj,k))
# The archived PTM card disables NQS, external bias-dependent resistances,
# distributed gate resistance and noise model 2. Leave inactive fields alone.
skip={'noiGd0','gtau','cqbb','cqdb','cqgb','cqsb','qgate','qbulk','qdrn','qsrc'}
order=[k for k in sorted(written) if not k[7:].startswith(('gcrg','gstot','gdtot')) and k[7:] not in skip]
classdef=''.join(' double '+name(obj,k)+';\n' for obj,k in params)
compact='--compact' in sys.argv
extra=(written-set(order)) if compact else set()
answer=''.join(' double '+name('here',k)+';\n' for k in sorted(written-extra))
(w/'layout.h').write_text('#pragma once\ntypedef struct {\n'+classdef+'} VClass;\ntypedef struct {\n'+answer+
                          ' double drain,gate,bulk,drn;\n} VAnswer;\n')
pack=''.join(' v->'+name(o,f)+'='+o+'->'+f+';\n' for o,f in params)
give=''.join(' here->'+k+'=r->'+name('here',k)+';\n' for k in order)
take=''.join(' r->'+name('here',k)+'=here->'+k+';\n' for k in order)
(w/'copies.inc').write_text('''
static inline void vpack(VClass *v, BSIM4v7model *model, BSIM4v7instance *here, CKTcircuit *ckt) {
 struct bsim4SizeDependParam *pParam=here->pParam;
'''+pack+'''}
static inline void vapply(BSIM4v7instance *here, const VAnswer *r) {
'''+give+'''}
static inline void vextract(VAnswer *r, BSIM4v7instance *here) {
'''+take+'''}
''')
def translate(m):
    obj,k=m.groups()
    if obj=='here' and k in extra:
        return 'omit_'+name(obj,k)
    return ('o->' if obj=='here' and k in written else 'p->')+name(obj,k)
kernel=re.sub(r'(model|pParam|here|ckt)->(\w+)',translate,body)
kernel=kernel.replace('goto finished;', 'goto emit;')
kernel=kernel.replace('BSIM4v7polyDepletion','vpoly')
# Fix flags only when the host guard has verified the class.
for key,val in dict(m_rdsMod=0,m_tnoiMod=0,h_trnqsMod=0,h_acnqsMod=0,h_rgateMod=1,
                    m_igcMod=1,m_igbMod=1,m_capMod=2,m_mobMod=0).items():
    kernel=re.sub(r'p->'+key+r'\b',str(val),kernel)
decl=strip(lines(101,238))
decl+=''.join('double omit_'+name('here',k)+';\n'for k in sorted(extra))
decl=re.sub(r'^#.*$','',decl,flags=re.M)
poly=lines(5326,5357).replace('int BSIM4v7polyDepletion','__device__ int vpoly')
charge=re.search('(?m)^#define CHARGE .*',(src/'include/ngspice/const.h').read_text()).group(0)
(w/'intrinsic.cuh').write_text(lines(1,22)+lines(34,60)+charge+'\n'+poly+'''
__device__ __forceinline__ void intrinsic(const VClass *p, VKey key, VAnswer *o) {
'''+decl+'''
    int ChargeComputationNeeded=key.cv;
    vds=key.ds; vgs=key.gs; vbs=key.bs; vbd=vbs-vds; vgd=vgs-vds;
    vses=vdes=0.; // unused under the guarded rdsMod
'''+kernel+'''
emit:
    o->drain=cdrain; o->gate=qgate; o->bulk=qbulk; o->drn=qdrn;
}
''')
# A GPU gather pass runs only the original prediction, bypass and voltage
# limiting. MODEINITPRED restores the same history again in the commit pass.
part=lines(256,699).replace('goto line755;', '{ if (gather) continue; goto line755; }').replace('goto line850;', '{ if (gather) continue; goto line850; }')
assert part.count('if (gather) continue;')==2
out=lines(1,68)+'#include "'+str(w/'client.inc')+'"\n'+lines(69,249)+'''
 int vx=vstart(inModel,ckt);
 int vgpu=vx && vs.gpu;
 int pass, ix=0, row=0;
 VKey key={0};
 VAnswer *va=NULL;
 VEntry *miss=NULL;
 for(pass=vgpu;pass>=0;--pass) {
   int gather=pass;
   model=(BSIM4v7model *)inModel;
   row=0;
   ix=-1;
'''+lines(250,255)+'''
 ++ix;
'''+part+'''
 if (vx) {
    key=(VKey){vds,vgs,vbs,vs.cls[ix],ChargeComputationNeeded};
    if (gather) {
        vs.slot->input[row++]=key;
        continue;
    }
 }
'''+lines(700,1003)+'''
 if (vx) {
    ++vs.eval;
    if (vgpu) {
        if (row>=vs.slot->n || memcmp(&key,&vs.slot->input[row],sizeof(key))) abort();
        va=&vs.slot->output[row++];
    } else {
        va=vlookup(&key,&miss);
    }
    if (va) {
        vapply(here,va);
        cdrain=va->drain; qgate=va->gate; qbulk=va->bulk; qdrn=va->drn;
        if (!ChargeComputationNeeded || model->BSIM4v7xpart<0) {
            here->BSIM4v7cqdb=here->BSIM4v7cqsb=here->BSIM4v7cqgb=here->BSIM4v7cqbb=here->BSIM4v7gtau=0;
        } else {
            here->BSIM4v7qgate=qgate; here->BSIM4v7qbulk=qbulk; here->BSIM4v7qdrn=qdrn;
            here->BSIM4v7qsrc=-(qgate+qbulk+qdrn);
        }
        goto vdone;
    }
 }
'''+lines(1004,3863)+'''
 if (vx && miss) {
    VAnswer *r=&miss->answer;
    vextract(r,here);
    r->drain=cdrain; r->gate=qgate; r->bulk=qbulk; r->drn=qdrn;
    vstore(miss,key);
 }
vdone: ;
'''+lines(3864,5320)+'''
 if (gather) vdispatch(row);
 else if (vgpu && row!=vs.slot->n) abort();
 }
'''+lines(5321,len(d))
# "vs" is an original scalar local name.
out=out.replace('vs.', 'vstate.')
target.write_text(out)
for f in ('client.inc','protocol.h'):
    shutil.copyfile('v11/'+f,w/f)
print('parameters, stores, transfers',len(params),len(written),len(order))
