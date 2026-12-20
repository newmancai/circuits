"""Extract exact integer access plans. Only row 1 may select a template."""
from pathlib import Path as P
import collections,hashlib,struct,sys,json,itertools,csv,io,tarfile
def decode(raw,limit):
 rows=[];stream=io.BytesIO(raw)
 while h:=stream.read(24):
  sig,start,phase,w,n,ops=struct.unpack('<6i',h)
  assert sig==0x46504c31 and n<=256 and w<=16384
  b=stream.read(4*(w+2*n))
  assert len(b)==4*(w+2*n)
  vec=list(struct.unpack('<%di'%(w+2*n),b))
  # KLU leaves packet offsets unspecified when a range is empty.
  # Represent them canonically and never read these offsets in generated C.
  n,nz,m,off,scale=vec[:5]
  j=6+n+nz+n
  bounds=vec[j:j+m+1]
  j+=m+1+3*n+1+off
  for a,z in zip(bounds,bounds[1:]):
   for col in range(a,z):
    for block in (w,w+n):
     size=0
     if z>a+1:size=vec[j];j+=size+1
     if not size:vec[block+col]=0
  assert j==w
  key=hashlib.sha256(struct.pack('<%di'%len(vec),*vec)).hexdigest()
  item=dict(key=key,w=w,n=n,signature=vec)
  rows.append((start,phase,key,ops,item))
 for a,b in zip(rows,rows[1:]+[(limit+1,)]):
  assert a[0]<=b[0]
  yield (a[0],a[1],a[2],a[3],a[4],b[0]-a[0])
def analyze(files):
 result=json.loads(files['result.json'])
 assert len(result['runs'])==100 and all(x['checked_points']==x['points']and x['accepted_eta']<1.e-10 for x in result['runs'])
 count=collections.Counter();primary=collections.Counter();store={};details=[]
 for row in result['runs']:
  ix=row['idx']
  data=files['layout_%d.bin'%row['schedule_pid']]
  for start,phase,key,ops,item,uses in decode(data,int(row['plan_calls'])):
   count[key]+=uses
   if ix==1:
    store[key]=item;primary[key]+=uses
   details.append(dict(row=ix,start=start,phase=phase,key=key,uses=uses,ops=ops))
 assert sum(count.values())==sum(x['plan_calls']for x in result['runs'])
 print('layouts',len(count),'changes',len(details),'calls',sum(count.values()),'distinct in row 1',len(primary))
 for k,n in count.most_common(8):print(k[:10],n,primary[k])
 # Save all distinct layouts of the first row. No frequency order from other rows.
 return [store[x]for x,_ in primary.most_common()],details
def read(p):
 if p.is_dir():
  d,=p.glob('*--kf')
  return {x.name:x.read_bytes()for x in d.iterdir()if x.name.startswith('layout_')or x.name=='result.json'}
 with tarfile.open(p,'r:gz')as f:return {P(x.name).name:f.extractfile(x).read()for x in f if '--kf/'in x.name and ('layout_'in x.name or x.name.endswith('result.json'))}
def main(target):
 p=P(target);templates,details=analyze(read(p))
 if p.is_dir():dest=p/'templates.json'
 else:
  dest=P('planlab/templates.json')
  with P('proof/plan_changes.csv').open('w',encoding='utf8',newline='')as f:
   w=csv.DictWriter(f,list(details[0]));w.writeheader();w.writerows(details)
 if dest.is_file():assert json.loads(dest.read_text())==templates
 else:dest.write_text(json.dumps(templates,separators=(',',':'))+'\n')
if __name__=='__main__':main(sys.argv[1])
