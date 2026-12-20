from pathlib import Path as P
import sys
v=P(sys.argv[1]);s=P('devices5/wide.py').read_text()
if not (v/'vecmath.c').exists():
 s=s[:s.index("edit('batch.ispc','double a[8];'")]+s[s.index("with (d/'prune.py'"):]
 s=s.replace('slimvec16','slim16')
exec(compile(s,'widen','exec'))
