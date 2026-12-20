"""Public100 diagnostic only. A tighter NGSPICE run is a sensitivity check,
not exact truth. Never modify input, candidate or archive to fit each other.
    python3 -B evidence/grid.py     # from the kit root with g00*-gridsense.tgz
"""
import numpy as np
from task2 import root,index,out,text,rkey,nodes
def main():
 rows=[]
 runs=[index(h+'-gridsense.tgz') for h in nodes]
 a,b=runs
 for i in range(1,101):
  k=rkey(i)
  def get(name):
   l='gridsense/'+name
   assert a[l][k]==b[l][k],(l,i)
   return np.array(text(a[l][k]))
  g=np.array(text((root/'golden'/k).read_bytes()))
  n=get('000--default');f=get('008--fine5');q=get('007--fine4')
  z=np.linspace(0,50e-6,4097)
  for j,name in [(1,'v_out'),(2,'v_inp')]:
   t=g[0];us=t*1e6
   def at(m,h=t):return np.interp(h,m[0],m[j])
   diff=at(n)-g[j]
   fine=at(f)-g[j]
   coarse=at(n)-at(f)
   sampling=at(n)-np.interp(t,n[0],at(f,n[0]))
   integration=coarse-sampling
   assert np.max(np.abs(diff-fine-sampling-integration))<1.e-14
   mv=lambda x:1e3*abs(x).mean()
   def dis(m):return mv(diff*m)
   stiff=(us>=30)&(us<35)
   rise=(us>=10)&(us<15)
   w=np.abs(diff).argmax()
   # Print precision upper bound for values written with %.6e.
   rounded=np.array([float('%.6e'%x) for x in at(n)])
   time=np.array([float('%.6e'%x) for x in n[0]])
   row=dict(case=i,signal=name,gold_points=len(t),default_points=len(n[0]),fine_points=len(f[0]),
    gold_step1_ns=t[1]*1e9,native_step1_ns=n[0,1]*1e9,
    gold_max_us=np.diff(t).max()*1e6,native_max_us=np.diff(n[0]).max()*1e6,
    gold_intervals_over_1us=int((np.diff(t)>1.00001e-6).sum()),
    mae_mV=mv(diff),worst_mV=abs(diff[w])*1000,when_us=t[w]*1e6,fall_mV=dis(stiff),
    rise_mV=dis(rise),other_mV=dis(~(stiff|rise)),fine_mV=mv(fine),fine4_to_5_mV=mv(at(q)-at(f)),
    sampling_mV=mv(sampling),integration_mV=mv(integration),coarse_mV=mv(coarse),
    uniform_mV=mv(at(n,z)-at(g,z)),uniform_fine_mV=mv(at(f,z)-at(g,z)),
    rounded_value_mV=mv(rounded-at(n)),rounded_time_mV=mv(np.interp(t,time,n[j])-at(n)),
    abs_error_sum=float(abs(diff).sum()),fall_abs_error_sum=float(abs(diff[stiff]).sum()))
   rows.append(row)
 out('grid_detail',rows)
 summary=[]
 for name in ('v_out','v_inp'):
  arows=[r for r in rows if r['signal']==name]
  def key(k):return np.array([r[k]for r in arows])
  for method in ('median','min','max','mean'):
   s=dict(signal=name,stat=method)
   for k in arows[0]:
    if k not in ('case','signal'):s[k]=getattr(np,method)(key(k))
   summary.append(s)
  print(name,'sum share 30-35 us',sum(key('fall_abs_error_sum'))/sum(key('abs_error_sum')))
 out('grid_stats',summary)
if __name__=='__main__':main()
