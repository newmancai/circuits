"""Use guarded specializations for BSIM4.5. Never use reference voltages.
The scalar model stays available. Each specialization is checked at first
entry for every MOS, before any stamp or instance is modified."""
from pathlib import Path as P
import sys,re
v=P(sys.argv[1])
opt=sys.argv[2]
# Physical zero contributions to the reverse tunneling current, geometry,
# model flags. Every value is rechecked on the live model (all instances).
zero=[2,5,13,16,29,30,31,87,93,97,104,123,136,144,145,147,162,167,168,169,170,175,184,190,200,201,202,205,209,210,212,213,214,215,217,223,227]
one=[34,88,94,113,114,125,193,204,237]
const=dict.fromkeys(zero,0);const.update(dict.fromkeys(one,1))
for nm in ('batch','dc'):
 f=v/(nm+'.ispc')
 s=f.read_text()
 if 'guard' in opt:
  i=s.index('if ((F(108) - vbs_jct)')
  j=s.index('if ((F(111) - vbs_jct)',i)
  t=s[i:j];assert len(t)>1450 and t.count('DEXP(')==8
  s=s[:i]+'T1=T2=T3=T4=1.0d;\n        dT1_dVb=dT2_dVb=dT3_dVb=dT4_dVb=0.0d;\n        '+s[j:]
  for k,value in const.items():s=s.replace(f'F({k})',f'({value}.0d)')
 if 'store' in opt:
  # Unique slot for each RHS/CSC contribution, including duplicates.
  # The caller consumes only unconditional slots under the checked flags.
  slots=re.findall(r'W\((\d+)\)\s*[-+]=',s)
  assert sorted(map(int,slots))==list(range(116))
  s=re.sub(r'(W\(\d+\))\s*([+-])=',r'\1 = 0.0d \2',s)
 f.write_text(s)
if 'guard' in opt:
 with (v/'guard.inc').open('a')as f:
  for k,value in const.items():f.write(f'\nif(K[{k}*H2T]!={value}.)return 0;')
  f.write('\n')
if 'store' in opt:
 with (v/'prune.py').open('a')as f:
  f.write(r"""
upd('    memset(stamps,0,','    if(h2use!=2)memset(stamps,0,')
""")
(v/'options').write_text((v/'options').read_text()+opt+'\n')
