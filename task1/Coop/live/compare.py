"""Compare exported voltages on both original grids. Also report a common
uniform-grid comparison, actual final time and point counts."""
from array import array
import re,math,hashlib
def binary(data):
 header,out=re.split(rb'Binary:\r?\n',data,maxsplit=1)
 n=int(re.search(rb'No. Points:\s*(\d+)',header)[1]);m=int(re.search(rb'No. Variables:\s*(\d+)',header)[1])
 if n<2 or len(out)!=n*m*8 or m!=2:raise ValueError("invalid raw")
 val=array('d');val.frombytes(out)
 if not all(map(math.isfinite,val)):raise ValueError('nonfinite')
 t=val[::m];y=val[1::m]
 if not all(x<z for x,z in zip(t,t[1:])):raise ValueError('time order')
 return t,y,hashlib.sha256(out).hexdigest()
def interp(t,y,q):
 out=[];j=0
 for v in q:
  while j+1<len(t) and t[j+1]<=v:j+=1
  if v<=t[0]:out.append(y[0])
  elif t[j]==v or j+1==len(t):out.append(y[j])
  else:out.append(y[j]+(v-t[j])/(t[j+1]-t[j])*(y[j+1]-y[j]))
 return out
def stats(a,b):
 n=len(a);x=sum(a)/n;y=sum(b)/n
 den=math.sqrt(sum((i-x)**2 for i in a)*sum((j-y)**2 for j in b))
 corr=sum((i-x)*(j-y) for i,j in zip(a,b))/den if den else float(a==b)
 delta=[abs(i-j) for i,j in zip(a,b)]
 return dict(mae=sum(delta)/n,rms=math.sqrt(sum(q*q for q in delta)/n),peak=max(delta),corr=min(1.,max(-1.,corr)))
def compare(ref,test):
 t,y,r=ref;q,z,h=test
 lo=max(t[0],q[0]);hi=min(t[-1],q[-1]);grid=[lo+(hi-lo)*i/2048 for i in range(2049)]
 metrics=[stats(y,interp(q,z,t)),stats(interp(t,y,q),z),stats(interp(t,y,grid),interp(q,z,grid))]
 end=abs(t[-1]-q[-1])<=max(1.e-22,1.e-10*abs(t[-1]))
 return dict(ref_points=len(t),points=len(q),end=q[-1],identical=h==r,sha=h,ref_sha=r,
     same_grid=t==q,span=max(y)-min(y),metrics=metrics,mae=max(d['mae'] for d in metrics),
     corr=min(d['corr'] for d in metrics),peak=max(d['peak'] for d in metrics),
     passed=end and all(d['corr']>.9 and d['mae']<.001 for d in metrics))
