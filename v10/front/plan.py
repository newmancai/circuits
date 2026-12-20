"""Lower only the verified Public100 hierarchy and supported expressions.
The binding plan contains parameter indices, never voltages or waveforms."""
from pathlib import Path
import os,re,struct,math,sys,hashlib
sys.path.insert(0,str(Path('sweep').resolve()))
from expand import read_table,instantiate,lib
def lower(a,params):
 names={k.lower():i for i,k in enumerate(params)}
 assert len(names)==len(params)
 defs={};stack=None
 for line in a.splitlines():
  line=line.lower().split('//',1)[0].strip()
  if line.startswith('.subckt '):
   assert stack is None
   stack=line.split()[1]
  elif line.startswith('.ends'):
   stack=None
  elif line.startswith('m'):
   assert stack and stack not in defs
   tags=dict(x.split('=',1)for x in line.split()[6:])
   assert not set(tags)-set('l w m nf as ad ps pd nrd nrs sa sb sd sca scb scc'.split())
   m=tags['m'].strip("'")
   if m.startswith('(1)*('):m=m[5:-1]
   l,w=tags['l'],tags['w']
   assert tags['nf']=='1'and l.startswith('l_')and w.startswith('w_')and m.startswith('m_')
   ext=int('as'in tags)
   if ext:
    for h,expr in [('as','480n*'),('ad','480n*'),('ps','960n+2*'),('pd','960n+2*'),('nrs','270n/'),('nrd','270n/')]:
     assert tags[h]=="'"+expr+"("+w+")'"
   defs[stack]=(line.split()[0],names[l],names[w],names[m],ext)
 ops=[]
 for line in a.splitlines():
  row=line.lower().split('//',1)[0].split()
  if not row:continue
  if row[0].startswith('xmosfet4t_'):
   x,l,w,m,ext=defs[row[-1]]
   ops.append(('m.xdut.xdut.'+row[0]+'.'+x,1,l,w,m,ext))
  elif row[0].startswith('ccapacitor_'):
   assert row[-1].strip('{}')=='c_cm2'
   ops.append(('c.xdut.xdut.'+row[0],2,names['c_cm2'],-1,-1,0))
  elif row[0].startswith('iiisource_'):
   assert row[-1]=='dc_ib1'
   ops.append(('i.xdut.xdut.'+row[0],3,names['dc_ib1'],-1,-1,0))
 assert len(ops)==len({x[0]for x in ops})==49
 assert {j for x in ops for j in x[2:5]if j>=0}==set(range(92))
 return ops
def prepare(root,d):
 a,params,rows,z=read_table((root/'public100.sp').read_bytes());assert len(rows)==100
 a=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
 ops=lower(a,params)
 (d/lib).write_bytes((root/lib).read_bytes())
 (d/'001.sp').write_bytes(instantiate(a,params,rows[0],z,True))
 with (d/'input.plan').open('wb')as f:
  f.write(struct.pack('<4i',0x4e535047,len(rows),len(params),len(ops)))
  for name,*fields in ops:
   assert len(name)<128
   f.write(struct.pack('<128s5i',name.encode('ascii'),*fields))
  for r in rows:
   vals=list(map(float,r));assert all(v>0 and math.isfinite(v)for v in vals)
   f.write(struct.pack('<92d',*vals))
 return rows
if __name__=='__main__':
 p=Path(sys.argv[1])
 p.mkdir(exist_ok=True)
 rows=prepare(Path('publicsrc/task2'),p)
 print('rows',len(rows),'unique',len(set(map(tuple,rows))))
