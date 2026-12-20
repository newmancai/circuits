// Independent CPU cross-check using ngspice-47's own KLU.
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <vector>
#include <cstdint>
#include <cmath>
#include <cstdlib>
#include <ctime>
extern "C" {
#include "ngspice/klu.h"
}
using namespace std;
struct Entry{int i,j;double a;};
static void require(bool b,const char *s){if(!b){fprintf(stderr,"FAIL %s\n",s);exit(3);}}
double now(){timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec*1.e3+ts.tv_nsec*1.e-6;}
int main(int argc,char **argv){
    setvbuf(stdout,nullptr,_IOLBF,0);
    require(argc==3,"klu matrix.mtx loops");
    const char *mode="KLU",*file=argv[1],*order="default";
    const int loops=atoi(argv[2]);
    require(loops>=0&&loops<=15,"loops");
    #include "input.inc"
    double t0=now();
    vector<int> ptr(n+1),row(m);vector<double> val(m),correction(n);
    for(int k=0;k<m;k++)ptr[j[k]+1]++;
    for(int i=0;i<n;i++)ptr[i+1]+=ptr[i];
    auto cur=ptr;
    for(int i=0;i<n;i++)for(int k=r[i];k<r[i+1];k++){
        int col=j[k],pos=cur[col]++;
        row[pos]=i;val[pos]=a[k];
    }
    klu_common cfg;
    require(klu_defaults(&cfg),"defaults");
    klu_symbolic *s=klu_analyze(n,ptr.data(),row.data(),&cfg);require(s!=nullptr,"KLU analysis");
    klu_numeric *d=klu_factor(ptr.data(),row.data(),val.data(),s,&cfg);require(d!=nullptr,"KLU first factor");
    auto solve=[&](double *z){require(klu_solve(s,d,n,1,z,&cfg),"KLU solve");};
    copy_n(b,n,x);solve(x);double first=now()-t0;
    printf("klu first=%.7f rank=%d\n",first,cfg.numerical_rank);
    auto check=[&](int k){
        long double xmax=0,res=0,comp=0,err=0,den=0;
        for(int i=0;i<n;i++){
            require(isfinite(x[i]),"KLU nonfinite");
            long double v=b[i],w=fabsl(b[i]);
            for(int t=r[i];t<r[i+1];t++){
                long double p=(long double)a[t]*x[j[t]];v-=p;w+=fabsl(p);
            }
            xmax=max(xmax,fabsl(x[i]));res=max(res,fabsl(v));comp=max(comp,fabsl(v)/max(w,1.e-300L));
            err+=((long double)x[i]-ref[i])*((long double)x[i]-ref[i]);den+=(long double)ref[i]*ref[i];
            correction[i]=double(v);
        }
        long double eta=res/max(1.e-300L,normA*xmax+normb),rel=sqrtl(err/max(den,1.e-300L));
        printf("Kcheck step=%d eta=%.10Lg rel2=%.10Lg component=%.10Lg\n",k,eta,rel,comp);
        return eta<=1.e-10&&rel<=1.e-6;
    };
    bool raw=check(0),repaired=raw;
    if(!raw){
        for(int k=1;k<=3;k++){
            solve(correction.data());
            for(int i=0;i<n;i++)x[i]+=correction[i];
            if(check(k)){repaired=true;break;}
        }
    }
    if(getenv("PAIRED_RHS")){
        const char *path=getenv("PAIRED_RHS");
        FILE *f=fopen(path,"rb");require(f,"pairs");
        int head[2];require(fread(head,4,2,f)==2&&head[0]==n,"header");
        require(!fseek(f,16L*n,SEEK_CUR),"seek");
        for(int col=1;col<head[1];col++){
            require(fread(b,8,n,f)==size_t(n)&&fread(ref,8,n,f)==size_t(n),"pair");
            normb=0.;for(int i=0;i<n;i++)normb=max(normb,fabs(b[i]));
            copy_n(b,n,x);solve(x);
            printf("additional col=%d\n",col);
            bool good=check(0);raw&=good;
            if(!good){
                for(int step=1;step<=3;step++){
                    solve(correction.data());
                    for(int i=0;i<n;i++)x[i]+=correction[i];
                    if(check(step)){good=true;break;}
                }
            }
            repaired&=good;
        }
        fclose(f);
    }
    printf("KLU_validation direct=%d with_correction=%d\n",int(raw),int(repaired));
    if(!raw)return 4;
    if(!loops)return 0;
    for(int it=-2;it<loops;it++){
        double t=now();
        require(klu_refactor(ptr.data(),row.data(),val.data(),s,d,&cfg),"KLU refactor");
        double u=now();copy_n(b,n,x);solve(x);
        double stop=now();verify();
        printf("Ktrial it=%d rf=%.8f tri=%.8f ms=%.8f\n",it,u-t,stop-u,stop-t);
    }
    klu_free_numeric(&d,&cfg);klu_free_symbolic(&s,&cfg);
    puts("KLU_PASS");
}
