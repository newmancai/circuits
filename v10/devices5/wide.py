"""Compile native 16-double workgroups, optional boundary sharing.
This still uses the original double model and AVX512 libmvec calls."""
import sys,os
from pathlib import Path
d=Path(sys.argv[1])
def edit(path,a,b,exact=True):
 f=d/path
 s=f.read_text()
 assert s.count(a)==1 if exact else a in s,(path,a)
 f.write_text(s.replace(a,b))
edit('wire.h','H2T=8,','H2T=16,')
edit('batch.ispc','H2T=8,','H2T=16,')
edit('batch.ispc','[(k)*8+programIndex]','[(k)*16+programIndex]',False)
edit('batch.ispc','double a[8];','double a[16];',False)
for k in ['exp','log']:
 edit('vecmath.c','_mm512_storeu_pd(a,_ZGVeN8v_'+k+'(_mm512_loadu_pd(a)));',
     'for(int i=0;i<16;i+=8)_mm512_storeu_pd(a+i,_ZGVeN8v_'+k+'(_mm512_loadu_pd(a+i)));')
with (d/'prune.py').open('a')as f:
 f.write(r'''
upd('(h2len[m]+7)&~7','(h2len[m]+15)&~15')
model=model.replace('*8]', '*H2T]').replace('*8+(k-i)]','*H2T+(k-i)]')
if 'packed' in (v/'options').read_text():
 # Public100's two model groups have the same guarded options; sign and all
 # physical parameters remain per lane. The boundary block may mix signs.
 st=model.index('    for(int u=0;u<m;u++){')
 end=model.index('    H2Mos q=',st)
 model=model[:st]+"""    for(int i=0;i<count;i++)h2ix[i]=i;
    padded=(count+15)&~15;
    h2nm=1;h2begin[0]=0;h2end[0]=padded;h2len[0]=count;
    for(int i=count;i<padded;i++)h2clone[i]=count-1;
"""+model[end:]
''')
(d/'options').write_text('slimvec16 '+sys.argv[2]+'\n')
