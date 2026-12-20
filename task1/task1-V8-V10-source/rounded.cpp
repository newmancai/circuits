// Optional diagnostic for ill-conditioned cases. Solve the *rounded* input
// with FP64 CPU factors and binary128 residual+iterate. The manufactured
// vector is used only to report distance. No factor/iterate ever reads it.
#include <cstdio>
#include <algorithm>
#include <vector>
#include <cstring>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <quadmath.h>
#include "cktso.h"
using namespace std;
struct Entry {int i,j;double a;};
static void require(bool ok,const char *msg){if(!ok){fprintf(stderr,"FAIL: %s\n",msg);exit(3);}}
#define OK(x) do{auto code=(x);if(code){fprintf(stderr,"FAIL line=%d code=%d %s\n",__LINE__,(int)code,#x);exit(2);}}while(0)
using Quad=__float128;
int main(int argc,char **argv){
    setvbuf(stdout,nullptr,_IOLBF,0);
    require(argc==4,"rounded matrix.mtx threads pair.bin");
    const char *file=argv[1],*mode="rounded",*order="default";
    #include "input.inc"
    int threads=atoi(argv[2]);
    ICktSo s=nullptr;int *ip=nullptr;const long long *op=nullptr;
    OK(CKTSO_CreateSolver(&s,&ip,&op));
    OK(CKTSO_Analyze(s,false,n,r,j,a,threads));
    OK(CKTSO_Factorize(s,a,false));
    OK(CKTSO_Solve(s,b,x,false,false));
    vector<Quad> sol(x,x+n),best(n);
    vector<double> res(n),delta(n);
    long double best_eta=1.e300L,sensitivity=1.e300L,last=1.e300L;
    int accepted=-1;
    for(int step=0;step<=12;step++){
        long double xm=0,rm=0,comp=0,num=0,den=0;
        for(int i=0;i<n;i++){
            Quad v=b[i];long double w=fabsl(b[i]);
            for(int k=r[i];k<r[i+1];k++){
                Quad p=(Quad)a[k]*sol[j[k]];v-=p;w+=fabsl((long double)p);
            }
            res[i]=(double)v;
            require(isfinite(res[i])&&isfinite((double)sol[i]),"nonfinite reference");
            rm=max(rm,fabsl((long double)v));xm=max(xm,fabsl((long double)sol[i]));
            comp=max(comp,fabsl((long double)v)/max(w,1.e-300L));
            long double e=(long double)(sol[i]-(Quad)ref[i]);num+=e*e;den+=(long double)ref[i]*ref[i];
        }
        long double rel=sqrtl(num/den),eta=rm/(normA*xm+normb);
        printf("quad step=%d eta=%.12Lg component=%.12Lg distance=%.12Lg last_change=%.12Lg\n",step,eta,comp,rel,last);
        if(step>0&&last<1.e-11L&&eta<best_eta){
            accepted=step;best_eta=eta;best=sol;sensitivity=rel;
        }
        if(accepted>=0&&best_eta<1.e-29L&&last<1.e-16L)break;
        OK(CKTSO_Solve(s,res.data(),delta.data(),false,false));
        long double dm=0,sm=0;
        for(int i=0;i<n;i++){
            dm+=(long double)delta[i]*delta[i];sm+=(long double)sol[i]*(long double)sol[i];
            sol[i]+=(Quad)delta[i];
        }
        last=sqrtl(dm/sm);
    }
    OK(CKTSO_DestroySolver(s));
    require(accepted>0&&best_eta<1.e-23L,"reference did not converge");
    printf("accepted step=%d norm_res=%.10Lg distance=%.10Lg\n",accepted,best_eta,sensitivity);
    for(int i=0;i<n;i++)x[i]=(double)best[i];
    FILE *out=fopen(argv[3],"wb");require(out,"output");
    int header[2]={n,1};
    require(fwrite(header,4,2,out)==2&&fwrite(b,8,n,out)==size_t(n)&&fwrite(x,8,n,out)==size_t(n),"pair");
    require(!fclose(out),"close");
}
