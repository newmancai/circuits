#include <algorithm>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <math.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sched.h>
#include "cktso.h"
extern "C" {
#include "ngspice/klu.h"
#ifdef HAVE_MUMPS
#include "dmumps_c.h"
#endif
void pardisoinit(void**,int*,int*);
void pardiso(void**,int*,int*,int*,int*,int*,double*,int*,int*,int*,int*,int*,int*,double*,double*,int*);
}
static double now(){
    timespec t; clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+1e-9*t.tv_nsec;
}
#define OK(call) do {int ret=(int)(call);if(ret){fprintf(stderr,"FAIL %s code %d line %d\n",#call,ret,__LINE__);exit(2);}} while(0)
static void require(int pass,const char *msg){if(!pass){fprintf(stderr,"%s\n",msg);exit(3);}}

struct Entry {int i,j; double a;};
int main(int argc,char **argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    require(argc==5,"bench input.mtx keep|drop solver threads");
    bool drop=!strcmp(argv[2],"drop");require(drop||!strcmp(argv[2],"keep"),"bad structure mode");
    FILE *fp=fopen(argv[1],"rb");require(fp!=nullptr,"no input");
    char line[2048];int n,nc,total;
    require(fgets(line,sizeof(line),fp)&&strstr(line,"matrix coordinate real "),"expected real coordinate");
    bool sym=strstr(line,"real symmetric");
    require(sym||strstr(line,"real general"),"expected symmetric or general");
    do {require(fgets(line,sizeof(line),fp)!=nullptr,"missing dimensions");} while(line[0]=='%');
    require(sscanf(line,"%d%d%d",&n,&nc,&total)==3&&n==nc&&n>0&&n<1000000&&total>0&&total<10000000,"size");
    Entry *input=new Entry[sym?2*total:total];
    int m=0,zeros=0;
    for(int k=0;k<total;++k){
        Entry e;
        require(fscanf(fp,"%d%d%lf",&e.i,&e.j,&e.a)==3&&e.i>=1&&e.i<=n&&e.j>=1&&e.j<=n&&isfinite(e.a),"bad entry");
        --e.i;--e.j;
        if(e.a==0){zeros+=1+(sym&&e.i!=e.j);if(drop)continue;}
        input[m++]=e;
        if(sym&&e.i!=e.j)input[m++]={e.j,e.i,e.a};
    }
    fclose(fp);
    std::sort(input,input+m,[](const Entry& a,const Entry& b){return a.i==b.i?a.j<b.j:a.i<b.i;});
    int *r=new int[n+1](),*j=new int[m];
    double *a=new double[m],*x=new double[n](),*ref=new double[n],*b=new double[n]();
    for(int i=0;i<n;i++)ref[i]=0.5+((uint32_t)i*2654435761u)/4294967296.;
    for(int k=0;k<m;k++){
        Entry e=input[k];r[e.i+1]++;j[k]=e.j;a[k]=e.a;
        if(k>0)require(input[k-1].i!=e.i||input[k-1].j!=e.j,"duplicate");
    }
    delete[] input;
    double normA=0,normb=0;
    for(int i=0;i<n;i++){
        r[i+1]+=r[i];double sum=0;
        for(int k=r[i];k<r[i+1];k++){sum+=fabs(a[k]);b[i]+=a[k]*ref[j[k]];}
        normA=fmax(normA,sum);normb=fmax(normb,fabs(b[i]));
    }
    printf("matrix=%s n=%d csr=%d zeros=%d sym=%d mode=%s order=%s\n",argv[1],n,m,zeros,sym,argv[2],argv[3]);
    auto verify=[&](){
        double res=0,xmax=0,err=0,den=0,component=0;
        for(int i=0;i<n;i++){
            require(isfinite(x[i]),"nonfinite solution");double v=-b[i],w=fabs(b[i]);
            for(int k=r[i];k<r[i+1];k++){double p=a[k]*x[j[k]];v+=p;w+=fabs(p);}
            require(isfinite(v)&&isfinite(w),"nonfinite residual");
            res=fmax(res,fabs(v));xmax=fmax(xmax,fabs(x[i]));component=fmax(component,fabs(v)/fmax(1e-300,w));
            err+=(x[i]-ref[i])*(x[i]-ref[i]);den+=ref[i]*ref[i];
        }
        double eta=res/(normA*xmax+normb),rel=sqrt(err/den);
        printf("eta=%.8g rel2=%.8g component=%.8g\n",eta,rel,component);
        require(eta<=1e-10 && rel<=1e-6,"numerical check failed");
    };

    const int threads=atoi(argv[4]);require(threads>=1 && threads<=48,"invalid threads");
    bool kl=!strcmp(argv[3],"klu"),ck=!strcmp(argv[3],"ckt"),fu=!strcmp(argv[3],"fused"),pd=!strcmp(argv[3],"pardiso"),mu=!strcmp(argv[3],"mumps");
    require(kl||ck||fu||pd||mu,"invalid backend");
    printf("solver=%s threads=%d cpu=%d\n",argv[3],threads,sched_getcpu());
    int *ap=nullptr,*ai=nullptr,*ir=nullptr,*jc=nullptr;double *ax=nullptr;
    klu_common cfg;klu_symbolic *symb=nullptr; klu_numeric *num=nullptr;
    ICktSo solver;int *ip;const long long *op;
    int mf=1,mno=1,mt=11,ph=0,err=0,nrhs=1,msglvl=0,parm[64]={},*perm=new int[n]();void*pt[64]={};
    auto pard=[&](int phase){
        ph=phase;pardiso(pt,&mf,&mno,&mt,&ph,&n,a,r,j,perm,&nrhs,parm,&msglvl,b,x,&err);OK(err);
    };
#ifdef HAVE_MUMPS
    DMUMPS_STRUC_C dm={};
    auto mum=[&](int phase){
        dm.job=phase;dmumps_c(&dm);if(dm.infog[0]!=0){fprintf(stderr,"MUMPS %d %d\n",dm.infog[0],dm.infog[1]);exit(4);}
    };
#else
    require(!mu,"MUMPS not linked");
#endif
    if(kl){
        ap=new int[n+1]();ai=new int[m];ax=new double[m];int *cursor=new int[n];
        for(int k=0;k<m;k++)ap[j[k]+1]++;
        for(int i=0;i<n;i++){ap[i+1]+=ap[i];cursor[i]=ap[i];}
        for(int i=0;i<n;i++)for(int k=r[i];k<r[i+1];k++){
            int id=cursor[j[k]]++;ai[id]=i;ax[id]=a[k];
        }
        delete[] cursor;
        klu_defaults(&cfg);
        symb=klu_analyze(n,ap,ai,&cfg);require(symb!=nullptr,"analyze fail");
        num=klu_factor(ap,ai,ax,symb,&cfg);require(num!=nullptr,"factor fail");
    }else if(ck||fu){
        OK(CKTSO_CreateSolver(&solver,&ip,&op));
        OK(CKTSO_Analyze(solver,false,n,r,j,a,threads));
        OK(CKTSO_Factorize(solver,a,false));
    }else if(pd){
        pardisoinit(pt,&mt,parm);parm[34]=1;pard(11);pard(22);
    }
#ifdef HAVE_MUMPS
    if(mu){
        dm.par=1;dm.sym=0;dm.comm_fortran=-987654;mum(-1);
        dm.icntl[0]=dm.icntl[1]=dm.icntl[2]=-1;dm.icntl[3]=0;
        ir=new int[m];jc=new int[m];
        for(int i=0;i<n;i++)for(int k=r[i];k<r[i+1];k++){ir[k]=i+1;jc[k]=j[k]+1;}
        dm.n=n;dm.nz=m;dm.irn=ir;dm.jcn=jc;dm.a=a;dm.rhs=x;mum(1);mum(2);
    }
#endif
    auto factor=[&](){
        if(kl){require(klu_refactor(ap,ai,ax,symb,num,&cfg),"klu refactor fail");}
        if(ck)OK(CKTSO_Refactorize(solver,a));
        if(pd)pard(22);
#ifdef HAVE_MUMPS
        if(mu)mum(2);
#endif
    };
    auto solve=[&](){
        if(kl){memcpy(x,b,n*8);require(klu_solve(symb,num,n,1,x,&cfg),"klu solve fail");}
        if(ck||fu)OK(CKTSO_Solve(solver,b,x,threads==1,false));
        if(pd)pard(33);
#ifdef HAVE_MUMPS
        if(mu){memcpy(x,b,n*8);mum(3);}
#endif
    };
    auto run=[&](){
        if(fu)OK(CKTSO_RefactorizeAndSolve(solver,a,b,x,false));
        else {factor();solve();}
    };
    solve();verify();
    for(int k=0;k<2;k++){run();verify();}
    if(getenv("WORKER")){
        puts("READY");int count=0;
        while(scanf("%d",&count)==1&&count>0){
            double start=now();
            for(int it=0;it<count;it++)run();
            double end=now();verify();
            printf("batch %.9f %.9f\n",start,end);
        }
    }else{
        for(int k=0;k<7;k++){
            double t=now();run();double duration=1000*(now()-t);
            verify();
            printf("trial %d %.9f\n",k,duration);
        }
    }
    if(kl){klu_free_numeric(&num,&cfg);klu_free_symbolic(&symb,&cfg);}
    if(ck||fu)OK(CKTSO_DestroySolver(solver));
    if(pd)pard(-1);
#ifdef HAVE_MUMPS
    if(mu)mum(-2);
#endif
    puts("PASS");
}
