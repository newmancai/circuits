// Compare the manufactured vector against solutions of the ACTUAL rounded
// systems, using an independent factorization and extended residuals.
#include <cstdio>
#include <algorithm>
#include <vector>
#include <cstring>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include "cktso.h"
using namespace std;
struct Entry {int i,j;double a;};
static void require(bool ok,const char *msg){if(!ok){fprintf(stderr,"FAIL: %s\n",msg);exit(3);}}
#define OK(x) do{auto code=(x);if(code){fprintf(stderr,"FAIL line=%d code=%d %s\n",__LINE__,(int)code,#x);exit(2);}}while(0)
int main(int argc,char **argv){
    setvbuf(stdout,nullptr,_IOLBF,0);
    require(argc==4,"condition matrix.mtx nthreads reference.bin");
    const char *file=argv[1],*mode="perturb",*order="default";
    #include "input.inc"
    int threads=atoi(argv[2]);
    vector<double> orig(a,a+m),xref(ref,ref+n),delta(n),z(n),best(n);
    ICktSo s=nullptr;int *ip=nullptr;const long long *op=nullptr;
    OK(CKTSO_CreateSolver(&s,&ip,&op));
    OK(CKTSO_Analyze(s,false,n,r,j,a,threads));
    OK(CKTSO_Factorize(s,a,false));
    FILE *out=fopen(argv[3],"wb");require(out,"reference file");
    for(int it=-2;it<7;it++){
        uint32_t seed=uint32_t(it+4)*2654435761u;
        for(int i=0;i<n;i++)ref[i]=xref[i]*(1.+((seed^(i*2246822519u))%31)*.0001);
        normA=normb=0;
        for(int i=0;i<n;i++){
            double sum=0;b[i]=0;
            for(int t=r[i];t<r[i+1];t++){
                double mul=1.+(int(((seed^(t*2246822519u))>>20)&255)-127)*1.e-10;
                a[t]=orig[t]*mul;sum+=fabs(a[t]);b[i]+=a[t]*ref[j[t]];
            }
            normA=fmax(normA,sum);normb=fmax(normb,fabs(b[i]));
        }
        OK(CKTSO_Refactorize(s,a));
        OK(CKTSO_Solve(s,b,x,false,false));
        long double bestComp=1.e300,bestRel=1.e300;
        for(int step=-1;step<=4;step++){
            long double rm=0,xm=0,comp=0,num=0,den=0;
            const double *candidate=step<0?ref:x;
            for(int i=0;i<n;i++){
                long double v=b[i],w=fabsl(b[i]);
                for(int k=r[i];k<r[i+1];k++){
                    long double p=(long double)a[k]*candidate[j[k]];
                    v-=p;w+=fabsl(p);
                }
                z[i]=double(v);
                rm=max(rm,fabsl(v));xm=max(xm,fabsl(candidate[i]));
                comp=max(comp,fabsl(v)/max(w,1.e-300L));
                long double e=(long double)candidate[i]-ref[i];
                num+=e*e;den+=(long double)ref[i]*ref[i];
            }
            long double rel=sqrtl(num/den);
            printf("condition trial=%d step=%d rel=%.10Lg eta=%.10Lg component=%.10Lg\n",it,step,rel,rm/(normA*xm+normb),comp);
            if(step>=0&&comp<bestComp){
                copy_n(candidate,n,best.begin());bestComp=comp;bestRel=rel;
            }
            if(step>=0&&step<4){
                OK(CKTSO_Solve(s,z.data(),delta.data(),false,false));
                for(int i=0;i<n;i++)x[i]+=delta[i];
            }
        }
        require(bestComp<1.e-9L&&isfinite(bestRel),"independent CPU reference");
        printf("rounded trial=%d rel=%.10Lg component=%.10Lg\n",it,bestRel,bestComp);
        require(fwrite(b,8,n,out)==size_t(n)&&fwrite(best.data(),8,n,out)==size_t(n),"reference write");
    }
    require(!fclose(out),"reference file close");OK(CKTSO_DestroySolver(s));
}
