"""Sensitivity study only. Never feed golden traces into the simulation."""
import sys,hashlib,os,json
from pathlib import Path
sys.path.insert(0,'sweep')
sys.path.insert(0,'reuse')
import common as c
from expand import load
jobs=[]
grid=[('default','',None),('sparse','',None),('gear2','method=gear maxord=2',None),
      ('lte','trtol=1',None),('rel4','reltol=1e-4 trtol=1',None),
      ('rel5','reltol=1e-5 trtol=1',None),
      ('gear4','method=gear maxord=2 reltol=1e-4 trtol=1',None),
      ('fine4','reltol=1e-4 trtol=1','5e-08'),('fine5','reltol=1e-5 trtol=1','2e-08')]
d=Path(sys.argv[1])
def change(src):
 a,p,r,z=load(src)
 if h:a=a.replace('.tran 1e-09 5e-05 0 1e-06 sweep','.tran 1e-09 5e-05 0 '+h+' sweep')
 return a,p,r,z
c.load=change
(d/'jobs.json').write_text(json.dumps(grid))
cache={};out=[]
for k,(name,opts,h) in enumerate(grid):
 path=d/f'{k:03d}--{name}';out.append(path)
 r=c.run(path,backend='sparse'if name=='sparse'else 'klu',clients=16,n=100,opts=opts,binpath=os.getenv('NG_BASE','fork47/orig'))
 print(name,'n',sum(v['points']for v in r['runs']))
 (path/'probe.txt').write_text((path/'001.sp').read_text())
for p in out:c.check(p,cache)
print('FINISHED')
