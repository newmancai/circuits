"""Hoist immutable BSIM expressions. All formulas and their FP order come
from the projected device kernel. No device parameters are provided offline.
Only previously eliminated fixed slots are recycled, after guard evaluation.
"""
from pathlib import Path as P
import re,json,runpy
slots=[2,5,13,16,29,30,31,87,93,97,104,123,136,144,145,147,162,167,168,169,170,175,184,190,200,201,202,205,209,210,212,213,214,215,217,223,227,34,88,94,113,114,125,193,204,237]
expr=[
 'F(105) * F(71)', 'F(105) * F(55)',
 'F(1) * F(74) + F(12) * F(73) + F(233) * (1.0d) * F(72)',
 'F(0) * F(58) + F(11) * F(57) + F(233) * (1.0d) * F(56)',
 'F(106) * F(90)','F(111) / Nvtmrsswg','F(110) / Nvtmrsswg',
 'F(121) / F(216)','F(224) - F(203)','F(163) * Leff','F(164) * F(232) * Leff',
 'sqrt(1.0d + F(189) / Leff)','F(181) + F(182) / Leff',
 'F(99) * F(203) / (F(232) + F(231))',
 'sqrt(1.0d + (0.0d) / Leff)',
 'F(101) * F(51)','F(176) * F(216)','F(81) / F(143)',
 'F(128) * F(122)','F(199) * F(188)','F(207) * F(188)',
 'F(133) + F(134) * Leff','F(127) * F(233)',
 'F(59) * F(0)','F(75) * F(1)','F(61) * F(11)',
 'F(60) * F(233) * (1.0d)','F(77) * F(12)','F(76) * F(233) * (1.0d)',
]
path={nm:v/(nm+'.ispc')for nm in ('batch','dc')}
source={nm:f.read_text()for nm,f in path.items()}
if key not in ('fold','tight','only'):raise ValueError(key)
records=[]
if key!='only':
 for index,code in enumerate(expr):
  slot=slots[index]
  assert 'F('+str(slot)+')'not in source['batch']
  assert 'F('+str(slot)+')'not in source['dc']
  total=0
  for name in source:
   s=source[name]
   pattern=r'\s+'.join(map(re.escape,code.split()))
   for m in re.finditer(pattern,s):
    # Do not reassociate a product appearing after another multiplication.
    front=s[:m.start()].rstrip()[-1]
    assert front in '=(+{-><',(code,front)
   s,count=re.subn(pattern,'F('+str(slot)+')',s)
   source[name]=s;total+=count
  assert total>0,(code,slot)
  c=code.replace('Nvtmrsswg','(F(106)*F(90))').replace('Leff','F(186)').replace('0d','0')
  c=re.sub(r'F\((\d+)\)',r'K[\1*H2T]',c)
  records.append((slot,c))
 fixed=P('fieldlab/table.inc').read_text()
 with (v/'guard.inc').open('a')as f:
  f.write('\nif(!(K[106*H2T]>0. && K[90*H2T]>0. && K[143*H2T]>0. && K[186*H2T]>0. && K[216*H2T]>0. && K[232*H2T]+K[231*H2T]>0. && K[186*H2T]+K[189*H2T]>0.))return 0;\n')
 fixed=fixed.replace('__COUNT__',str(len(records)))
 fixed=fixed.replace('__CALCULATE__','\n    '.join('vals[%d]=%s;'%(j,c)for j,(k,c)in enumerate(records)))
 fixed=fixed.replace('__WRITE__','\n    '.join('K[%d*H2T]=vals[%d];'%(k,j)for j,(k,c)in enumerate(records)))
 with (v/'prune.py').open('a')as f:
  f.write('\nupd("static int h2seq,",'+repr(fixed+'\nstatic int h2seq,')+')\n')
  f.write('upd("if(!h2guard(K)){h2use=0;return 0;}", "if(!h2guard(K)){h2use=0;return 0;}\\n                if(hh_strict && h2use==2)fprepare(K);")\n')
 print('hoist',len(records))
if key!='fold':
 args=runpy.run_path('fieldlab/flags.py',init_globals=globals())
 source=args['source']
for name,p in path.items():p.write_text(source[name])
(v/'derived.json').write_text(json.dumps(records))
