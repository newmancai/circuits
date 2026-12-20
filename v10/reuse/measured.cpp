// Offline counterfactual on captured *live* independent numeric trajectories.
// No factor of a target is used to construct the donor candidate. Check all
// three generations of fixed-point refinement against the target CSC.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <cmath>
#include <vector>
#include <memory>
#include <string>
#include <ctime>
extern "C" {
#include "ngspice/klu.h"
}
using namespace std;
static void insist(bool x){if(!x){fprintf(stderr,"cross-check failed\n");exit(2);}}
struct Series {
 int n,nz,stride,frames;
 vector<int> p,i,it;
 vector<double> z;
 Series(const char *d,int id){
  char s[2048];snprintf(s,sizeof s,"%s/test_%03d.csc",d,id);
  FILE *f=fopen(s,"rb");insist(f!=nullptr);
  insist(fread(&n,4,1,f)==1&&fread(&nz,4,1,f)==1&&n==126&&nz==758);
  p.resize(n+1);i.resize(nz);
  insist(fread(p.data(),4,n+1,f)==n+1u && fread(i.data(),4,nz,f)==nz+0u);
  long start=ftell(f);fseek(f,0,SEEK_END);long bytes=ftell(f)-start;
  stride=5+n+nz;frames=bytes/(8*stride);
  insist(frames>0&&bytes==frames*8*stride);
  fseek(f,start,SEEK_SET);z.resize(bytes/8);
  insist(fread(z.data(),8,z.size(),f)==z.size());fclose(f);
  for(int r=0;r<frames;r++){
   it.push_back((r&&at(r)[2]==at(r-1)[2])?it.back()+1:0);
  }
 }
 double* at(int j){return z.data()+j*stride;}
 int pick(double *q,int no){
  double best=1.e90;int pos=-1;
  for(int j=0;j<frames;j++){
   double *v=at(j);
   // All donor results exist before target in this optimistic test.
   double cost=fabs(v[0]-q[0])/max(v[1],q[1])+fabs(log(v[1]/q[1]))+
               .5*abs(min(no,6)-min(it[j],6))+2.*(v[4]!=q[4]);
   if(cost<best){best=cost;pos=j;}
  }
  insist(pos>=0);return pos;
 }
};
double clock_us(){timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return 1e6*t.tv_sec+.001*t.tv_nsec;}
struct Plan{
 Series &a;
 klu_common c;
 klu_symbolic *s;
 vector<klu_numeric*> d;
 Plan(Series &u):a(u),d(a.frames,nullptr){insist(klu_defaults(&c));s=klu_analyze(a.n,a.p.data(),a.i.data(),&c);insist(s!=nullptr);}
 klu_numeric* get(int j){
  if(!d[j])d[j]=klu_factor(a.p.data(),a.i.data(),a.at(j)+5,s,&c);
  insist(d[j]!=nullptr);return d[j];
 }
 ~Plan(){for(auto &v:d)if(v)klu_free_numeric(&v,&c);klu_free_symbolic(&s,&c);}
 bool solve(klu_numeric* t,double *x){return klu_solve(s,t,a.n,1,x,&c);}
};
static double absolute, scaled, maxabs, minabs, normed, delta;
static int idx;
static double residual(const Series &a,double *m,const double *x,double *r){
 double acc[128],w=0.,mx=1.e-80;maxabs=0;scaled=0;absolute=0;minabs=1.e99;idx=0;
 for(int i=0;i<a.n;i++){r[i]=m[a.nz+i];acc[i]=fabs(r[i]);}
 for(int j=0;j<a.n;j++){
  if(!isfinite(x[j]))return INFINITY;
  for(int k=a.p[j];k<a.p[j+1];k++){
   int row=a.i[k];double v=m[k]*x[j];r[row]-=v;acc[row]+=fabs(v);
  }
 }
 for(int i=0;i<a.n;i++){
  if(!isfinite(r[i])||!isfinite(acc[i]))return INFINITY;
  double error=fabs(r[i]);
  double e=error/(acc[i]+1.e-12);
  mx=max(mx,acc[i]);
  maxabs=max(maxabs,error);scaled=max(scaled,error/(1.e-12+1.e-6*acc[i]));
  if(e>w){w=e;idx=i+1;absolute=error;minabs=acc[i];}
 }
 normed=maxabs/mx;return w;
}
int main(int argc,char **argv){
 insist(argc==3);Series anchor(argv[1],1);Plan cache(anchor);
 for(int j=0;j<anchor.frames;j++)cache.get(j);
 printf("case,frame,donor,step,iter,dt,gap,columns,entries,same_time,bitwise,initial,ir1,ir2,ir3,ok_at,fresh,refsolve_us,base_us,ir1_us,ir2_us,ir3_us,idx,abs_at_max,den,max_abs,scaled,normed,error0,error1,error2,error3,x0,x1,x2,x3\n");
 for(int id=2;id<=atoi(argv[2]);id++){
  Series t(argv[1],id);insist(t.i==anchor.i&&t.p==anchor.p);
  Plan local(t);auto d=local.get(0);
  for(int j=0;j<t.frames;j++){
   double *q=t.at(j),*m=q+5,*b=m+t.nz,x[128],r[128];
   int k=anchor.pick(q,t.it[j]);double *v=anchor.at(k),*old=v+5;
   int cols=0,diff=0;
   for(int h=0;h<t.n;h++){
    int f=diff;
    for(int s=t.p[h];s<t.p[h+1];s++)diff+=old[s]!=m[s];
    cols+=diff!=f;
   }
   double ref=clock_us();
   insist(klu_refactor(t.p.data(),t.i.data(),m,local.s,d,&local.c));
   copy_n(b,t.n,x);insist(local.solve(d,x));
   ref=clock_us()-ref;
   double base=residual(t,m,x,r);
   int row=idx;double abs0=absolute,den=minabs,m0=maxabs,s0=scaled,n0=normed;
   double reference[128],test[4],xdiff[4];copy_n(x,t.n,reference);
   double mark=clock_us();copy_n(b,t.n,x);auto h=cache.get(k);insist(cache.solve(h,x));
   double err[4],elapsed[4];int ok=-1;
   for(int z=0;z<=3;z++){
    if(z){insist(cache.solve(h,r));for(int e=0;e<t.n;e++)x[e]+=r[e];}
    err[z]=residual(t,m,x,r);
    test[z]=scaled;xdiff[z]=0.;
    for(int e=0;e<t.n;e++)xdiff[z]=max(xdiff[z],fabs(x[e]-reference[e])/(1.e-9+1.e-6*fabs(reference[e])));
    if(ok<0&&err[z]<=5.e-13)ok=z;
    elapsed[z]=clock_us()-mark;
   }
   printf("%d,%d,%d,%.0f,%d,%.9g,%.9g,%d,%d,%d,%d,%.7g,%.7g,%.7g,%.7g,%d,%.7g,%.5f,%.5f,%.5f,%.5f,%.5f,%d,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g,%.7g\n",
    id,j,k,q[2],t.it[j],q[1],fabs(q[0]-v[0]),cols,diff,q[0]==v[0],!memcmp(m,old,t.nz*8),err[0],err[1],err[2],err[3],ok,base,ref,elapsed[0],elapsed[1],elapsed[2],elapsed[3],row,abs0,den,m0,s0,n0,test[0],test[1],test[2],test[3],xdiff[0],xdiff[1],xdiff[2],xdiff[3]);
  }
 }
}
