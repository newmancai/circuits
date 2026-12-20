"""NIiter owns the lifetime of the per-iteration cache."""
from pathlib import Path as P
p=P('fork47/ngspice-47/src/maths/ni/niiter.c')
s=p.read_bytes().decode('latin1')
def replace(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a))
 s=s.replace(a,b)
a='            error = CKTload(ckt);'
replace(a,'            extern void sc_begin(CKTcircuit*,int);\n            sc_begin(ckt,iterno);\n'+a)
a='            if (!OldCKTstate0)\n'
b='(size_t) ckt->CKTnumStates * sizeof(double));'
block=s[s.index(a):s.index(b,s.index(a))+len(b)]
assert block.count('OldCKTstate0')==3 and 'memcpy(' in block
replace(block,'            extern int sc_need_old(CKTcircuit*);\n            if(sc_need_old(ckt)){\n'+block+'\n            }')
assert '(ckt->CKTnodeDamping != 0)' in s
p.write_bytes(s.encode('latin1'))
