"""Produce a telemetry kernel, or a guarded model transformation."""
from pathlib import Path as P
import sys,os,re,runpy
v=P(sys.argv[1])
key=sys.argv[2]
if key=='observe':
 for name in ('batch','dc'):
  f=v/(name+'.ispc')
  s=f.read_text();here=' W(H2W)=noncon;'
  assert s.count(here)==1 and 'if ((0.0d))'in s[s.index('W(107)'):s.index('W(112)')]
  f.write_text(s.replace(here,' W(112)=vgs; W(113)=vds; W(114)=vbs;\n'+here))
 with (v/'prune.py').open('a')as f:
  text=P('fieldlab/observe.inc').read_text()
  f.write('\nupd("static int h2seq,",'+repr(text+'\nstatic int h2seq,')+')\n')
  f.write('upd("    double t2=h2now();","    if(hh_strict && h2use==2)field_track(h,fixed,stamps,dc);\\n    double t2=h2now();")\n')
elif key=='plain':pass
else:
 runpy.run_path('fieldlab/model.py',init_globals={'v':v,'key':key})
