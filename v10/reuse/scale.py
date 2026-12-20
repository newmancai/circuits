"""Use SI absolute error as a second independent diagnostic.
A stringent componentwise test can also reject a freshly factored solve
at tiny RHS rows. Keep it separate from this SPICE-scale sensitivity test."""
from pathlib import Path
p=Path("reuse/cross.cpp")
s=p.read_text()
def edit(a,b):
 global s
 assert s.count(a)==1
 s=s.replace(a,b)
edit('static double residual','''static double absolute, scaled, maxabs, minabs, normed, delta;
static int idx;
static double residual''')
edit('double acc[128],w=0.;','double acc[128],w=0.,mx=1.e-80;maxabs=0;scaled=0;absolute=0;minabs=1.e99;idx=0;')
edit('w=max(w,fabs(r[i])/(acc[i]+1.e-12));','''double error=fabs(r[i]);
  double e=error/(acc[i]+1.e-12);
  mx=max(mx,acc[i]);
  maxabs=max(maxabs,error);scaled=max(scaled,error/(1.e-12+1.e-6*acc[i]));
  if(e>w){w=e;idx=i+1;absolute=error;minabs=acc[i];}''')
edit('return w;','normed=maxabs/mx;return w;')
edit('ir3_us\\n','ir3_us,idx,abs_at_max,den,max_abs,scaled,normed,error0,error1,error2,error3,x0,x1,x2,x3\\n')
edit('double base=residual(t,m,x,r);','''double base=residual(t,m,x,r);
   int row=idx;double abs0=absolute,den=minabs,m0=maxabs,s0=scaled,n0=normed;
   double reference[128],test[4],xdiff[4];copy_n(x,t.n,reference);''')
edit('if(ok<0&&err[z]<=5.e-13)ok=z;', '''test[z]=scaled;xdiff[z]=0.;
    for(int e=0;e<t.n;e++)xdiff[z]=max(xdiff[z],fabs(x[e]-reference[e])/(1.e-9+1.e-6*fabs(reference[e])));
    if(ok<0&&err[z]<=5.e-13)ok=z;''')
edit('%.5f\\\\n",'.replace('\\\\','\\'), '%.5f,%d'+',%.7g'*13+'\\n",')
edit('elapsed[3]);','elapsed[3],row,abs0,den,m0,s0,n0,test[0],test[1],test[2],test[3],xdiff[0],xdiff[1],xdiff[2],xdiff[3]);')
Path('reuse/measured.cpp').write_text(s)
