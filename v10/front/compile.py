from pathlib import Path as P
import sys
d=P(sys.argv[1])/'ngspice-47/src'
p=d/'main.c'
q=d/'h2-main.orig'
if not q.exists():q.write_bytes(p.read_bytes())
s=q.read_bytes().decode('latin1')
s=s.replace('#include "ngspice/randnumb.h"', '#include "ngspice/randnumb.h"\n#include "fork.inc"')
if '#include "fork.inc"'not in s:
 i=s.index('#include "ngspice/devdefs.h"');j=s.index('\n',i)
 s=s[:j]+'\n#include "fork.inc"'+s[j:]
k='            int error2 = ft_dorun(ft_rawfile);'
assert s.count(k)==1
s=s.replace(k,'''            snapshot_f((CKTcircuit*)ft_curckt->ci_ckt);
'''+k)
f=P('front/bind.inc').read_text()
if len(sys.argv)>2:
 master=P('front/master.inc').read_text()
 import os
 if os.getenv('H2_DC_FORK'):
  import runpy
  master=runpy.run_path('checkpoint/patch.py')['prepare'](master)
 if os.getenv('H2_FALLBACK'):
  mark='        unsetenv("H2_WATCH");unsetenv("H2_GUESS");unsetenv("H2_CHORD");'
  assert master.count(mark)==1
  master=master.replace(mark,mark+'\n'+P('engine/fallback.inc').read_text())
  if P('engine/factor.inc').exists():
   def inject(a,b):
    global master
    assert master.count(a)==1
    master=master.replace(a,a+'\n'+b)
   inject('    apply_f(ix,0);', '    extern void hfc_client(int,int);\n    hfc_client(ix,retry);')
   if P('study/escape.inc').exists():
    inject('    apply_f(ix,0);','    extern void hc_client(int,int);\n    hc_client(ix,retry);')
    inject('    for(int i=0;i<n;i++)schedule[i]=i;','    extern void hc_parent(int);\n    hc_parent(getoption_f("H2_BRANCH",0));')
   inject('    for(int i=0;i<n;i++)schedule[i]=i;','    extern void hfc_begin(const double*,int,int,int);\n    hfc_begin(&rowdata[0][0],n,92,getoption_f("H2_FACTOR_CACHE",0));')
   inject('        unsetenv("H2_WATCH");unsetenv("H2_GUESS");unsetenv("H2_CHORD");','        unsetenv("H2_FACTOR_CACHE");')
 f=f.replace('/*MASTER*/',master).replace('/*ENTER*/','master_f(file);')
(d/'fork.inc').write_text(f)
p.write_bytes(s.encode('latin1'))
