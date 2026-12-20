"""Generate the in-process branch and a small transfer protocol.
The simulator is still responsible for accepting every step, limiting
voltages, forming its own history, solving its own system and output."""
from pathlib import Path as P
import sys
v=P(sys.argv[1]).resolve()
d=P(sys.argv[2])/'ngspice-47/src'
t=d/'spicelib/devices/bsim4v5'
s=P('devices/client.inc').read_text().replace('4v7','4v5').replace('bsim4SizeDependParam','bsim4v5SizeDependParam')
def extract(a,b):return s[s.index(a):s.index(b,s.index(a))]
body=extract('    H2Mos *h=h2m;', '    h2seq++;')
body=body.replace('h->bad=0;', 'h->bad=0;h->version=sweepGuide&&!!(ckt->CKTmode&MODEINITPRED);')
body=body.replace('#include "read-fixed.inc"','#include "read-fixed.inc"\n                if(!h2guard(K)){h2use=0;return 0;}')
body=body.replace('#include "read-values.inc"','#include "read-values.inc"\n            if(h->version){\n                #include "guide.inc"\n            }')
body=body.replace('int i=at++;if(i>=h->count)exit(127);','int i=h2ix[at++];if(i>=h->padded)exit(127);')
commit=s[s.index('    at=0;'):].replace('int i=at++,start=', 'int i=h2ix[at++],start=')
model=P('devices5/model.inc').read_text().replace('/*PACK*/',body).replace('/*COMMIT*/',commit)
for k in ['read-values','read-fixed','commit-values','commit-stamps','guide','guard']:
 model=model.replace('#include "'+k+'.inc"',(v/(k+'.inc')).read_text())
for k in ['remote','prune']:
 if (v/(k+'.py')).exists():exec((v/(k+'.py')).read_text())
(t/'wire.h').write_bytes((v/'wire.h').read_bytes())
(t/'mos5.inc').write_text(model)
ld=t/'b4v5ld.c'
p=t/'orig-bsim.c'
if not p.exists():p.write_bytes(ld.read_bytes())
z=p.read_bytes().decode('latin1')
mark='int\nBSIM4v5load('
assert z.count(mark)==1
z=z.replace(mark,'#include "mos5.inc"\n'+mark)
pos=z.index('{',z.index(mark))+1
z=z[:pos]+'\n    if(h2model(inModel,ckt))return OK;'+z[pos:]
ld.write_bytes(z.encode('latin1'))
x=d/'Makefile'
first=x.read_text().split('# H2SIMD-EXTRA')[0]
x.write_text(first+'\n# H2SIMD-EXTRA\nLIBS += '+str(v/'scalar.o')+' '+str(v/'batch.o')+' -lm\n')
if (v/'math.o').exists():
 with x.open('a')as f:f.write('LIBS += '+str(v/'math.o')+' -lmvec -lm\n')
for f in [ld,t/'mos5.inc']:(v/f.name).write_bytes(f.read_bytes())
