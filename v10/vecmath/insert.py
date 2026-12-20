"""Place the libm-compatible implementation at selected ISPC call sites."""
import sys,re
from pathlib import Path as P
d=P(sys.argv[1]);mode=sys.argv[2]
src=P('vecmath/direct.inc').read_text()
table=(d/'constants.inc').read_text()
def build(text):
 i=text.index('struct H2Mos')
 raw=text[:i].replace('pack_exp','raw_exp').replace('pack_log','raw_log')
 assert raw.count('raw_exp')==raw.count('raw_log')==1
 pre=raw+table+src
 return pre,text[i:]
sample,_=build((d/'batch.ispc').read_text())
(d/'test.ispc').write_text(sample+r'''
export void vmcheck(uniform double src[],uniform double dst[],uniform int ln){
 double v=src[programIndex];
 if(ln)dst[programIndex]=vm_log(v);
 else dst[programIndex]=vm_exp(v);
}
''')
if mode=='check':sys.exit(0)
for f in ('batch','dc'):
 p=d/(f+'.ispc')
 pre,text=build(p.read_text())
 assert mode in ('exp','both','center','log','none')
 sub={'exp':'vm_exp'if mode in ('exp','both','center')else 'raw_exp','log':'vm_log'if mode in ('log','both')else 'raw_log'}
 for key,dest in sub.items():text=text.replace('pack_'+key+'(',dest+'(')
 p.write_text(pre+text)
