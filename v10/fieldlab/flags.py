"""Specialize additional constants found in all devices of ONE calibration row.
Every constant is bit-checked before adoption. No output voltage is involved."""
import re,struct,json
from pathlib import Path as P
constants={int(k):float(x)for k,x in json.loads(P('fieldlab/calibration.json').read_text()).items()}
for k in slots:
 if k in constants:del constants[k]
added=0;changes=0
with (v/'guard.inc').open('a')as g:
 for k,x in sorted(constants.items()):
  a='F('+str(k)+')'
  if not any(a in s for s in source.values()):continue
  b='('+repr(x)+'d)'
  bits=struct.unpack('<Q',struct.pack('<d',x))[0]
  g.write('\n{uint64_t bits;memcpy(&bits,K+%d*H2T,8);if(bits!=UINT64_C(0x%016x))return 0;}'%(k,bits))
  added+=1
  for key in source:
   changes+=source[key].count(a)
   source[key]=source[key].replace(a,b)
 g.write('\n')
print('model constants',added,'uses',changes)
