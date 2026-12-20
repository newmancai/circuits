"""Resolve the supplied .data ps table into ordinary NGSPICE input decks.
No coefficient, stop time, tolerance, device model or connectivity is changed.
"""
from pathlib import Path
import hashlib,sys,re,csv,io
lib='bc018_v1p14_rev2_minimal.lib'
def read_table(b):
 text=b.decode('utf8').replace('\r\n','\n')
 a,mat=re.split(r'(?im)^\.data\s+ps\s*\n',text)
 table,z=re.split(r'(?im)^\.enddata\s*$',mat)
 line=[l.split() for l in table.splitlines() if l.strip()]
 params=line[0];rows=line[1:]
 assert len(params)==len(set(params))==92 and all(len(x)==92 for x in rows)
 assert all(re.fullmatch(r'[-+.0-9eE]+',x) for r in rows for x in r)
 assert re.findall(r'(?im)^\.param[ \t]+(\w+)=',a)==params
 assert re.findall(r'(?im)^\.tran .+$',a)==['.tran 1e-09 5e-05 0 1e-06 sweep data=ps']
 assert ".lib '"+lib+"' tt_n18_p18" in a
 assert not re.search(r'(?im)^\s*\.(?:control|include|exec|shell)\b',text)
 return a,params,rows,z
def instantiate(a,params,r,z,klu=True,safe=False):
 values=dict(zip(params,r))
 a=re.sub(r'(?im)^(\.param[ \t]+)(\w+)=[^\n]+$',lambda m:m[1]+m[2]+'='+values[m[2]],a)
 a=a.replace(' sweep data=ps','')
 if safe:a=re.sub(r'[ \t]+//[^\n]*','',a)
 z=z.replace('.print tran v(v_out) v(v_inp)','.save v(v_out) v(v_inp)')
 if klu:z='\n.options klu\n'+z
 return (a+z).encode('utf8')
def load(root='publicsrc/task2'):
 root=Path(root)
 a,ps,rows,z=read_table((root/'public100.sp').read_bytes())
 assert len(rows)==100
 for n in (8,16):
  m,names,part,last=read_table((root/f'public{n:02d}.sp').read_bytes())
  assert part==rows[:n] and names==ps and last==z
  assert m.split('* -- Datasweep:')[0]==a.split('* -- Datasweep:')[0]
 meta=list(csv.DictReader(io.StringIO((root/'sweep.csv').read_text(encoding='utf-8-sig'))))
 assert len(meta)==len(rows)
 for i,(d,r) in enumerate(zip(meta,rows),1):
  assert str(i)==d['row_id'] and d['golden']==f'golden/test_{i:03d}_tran.out'
  assert [float(d[k])for k in ps]==list(map(float,r))
 return a,ps,rows,z
def write(p,b):
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
def create(dst,root='publicsrc/task2',klu=True,safe=False):
 r=Path(root);d=Path(dst);d.mkdir(exist_ok=True,parents=True)
 a,params,rows,z=load(r)
 write(d/lib,(r/lib).read_bytes())
 for i,v in enumerate(rows,1):write(d/f'{i:03d}.sp',instantiate(a,params,v,z,klu,safe))
 print('prepared',len(rows),'decks',len(params),'parameters','klu',klu,'comments',not safe)
if __name__=='__main__':create(sys.argv[1],klu='--original'in sys.argv or '--spmatrix'not in sys.argv,safe='--safe'in sys.argv)
