"""Instrument or conditionally specialize the local structural plan."""
from pathlib import Path as P
import sys
root=P(sys.argv[1])
mode=sys.argv[2]
s=(root/'orig.c').read_bytes().decode('latin1')
def edit(a,b):
 global s
 if s.count(a)!=1:raise ValueError((a,s.count(a)))
 s=s.replace(a,b)
def add(a,b):edit(a,b+'\n'+a)
if mode=='trace':
 add('static int kf_setup(',P('planlab/dump.inc').read_text())
 add('p->moff=off;p->valid=1;return 1;','plan_store(p);')
else:
 import emit
 s=emit.build(s,root,mode)
(root/'installed.c').write_bytes(s.encode('latin1'))
