"""Optional post-Newton trust policy. Only uses local solver state.
The fresh retry is isolated at the fork boundary, costs included."""
from pathlib import Path as P
import sys
v=P(sys.argv[1])
with (v/'prune.py').open('a')as f:f.write(r'''
upd('static int h2dc,',r"""extern void exactTR(const H2Mos*,const double*,double*,double*);
extern void exactDC(const H2Mos*,const double*,double*,double*);
static int hh_strict;
static int h2dc,""")
upd('        h2dc=getenv(', '        hh_strict=getenv("H2_EXACT")?atoi(getenv("H2_EXACT")):0;\n        h2dc=getenv(')
upd('(dc?batchDC:batch8)(h,fixed+i*H2P', '(hh_strict?(dc?exactDC:exactTR):(dc?batchDC:batch8))(h,fixed+i*H2P')
''')
