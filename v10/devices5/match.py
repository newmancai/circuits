import sys,struct,re,math
from pathlib import Path
def parse(fn):
 b=Path(fn).read_bytes()
 n,nz=struct.unpack_from('ii',b)
 ap=struct.unpack_from(f'{n+1}i',b,8)
 ai=struct.unpack_from(f'{nz}i',b,8+4*(n+1))
 m=n+nz+5
 data=memoryview(b)[8+4*(n+1+nz):].cast('d')
 ij=['t','dt','step','index','order']+[(ai[k]+1,i+1)for i in range(n)for k in range(ap[i],ap[i+1])]+[(i+1,0)for i in range(n)]
 return ij,[data[i:i+m]for i in range(0,len(data),m)]
a,x=parse(sys.argv[1]);b,y=parse(sys.argv[2]);assert a==b
print('len',len(x),len(y))
first=0
for j,(u,v) in enumerate(zip(x,y)):
 if u==v:continue
 diffs=sorted(((abs(w-z)/(abs(w)+abs(z)+1e-30),i,w,z)for i,(w,z) in enumerate(zip(u,v))if w!=z),reverse=True)
 print(j,u[:5].tolist(),len(diffs),'maxerr',diffs[0][0],'abs',max(abs(w-z)for _,_,w,z in diffs))
 for diff,i,w,z in diffs[:8] if not first or diffs[0][0]>1e-5 else []:print(a[i],w,z)
 first+=1
 if first>=4:break
