// Single H200, general CSR (symmetric inputs expanded), one deterministic RHS.
#include <algorithm>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <math.h>
#include <string.h>
#ifndef CHECK_INPUT
#include <time.h>
#include <cuda_runtime.h>
#include <cudss.h>
#if CUDSS_VERSION_MAJOR == 0
#define MY_I CUDSS_R_32I
#define MY_D CUDSS_R_64F
#else
#define MY_I CUDA_R_32I
#define MY_D CUDA_R_64F
#endif
static double now(){
    timespec t; clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+1e-9*t.tv_nsec;
}
#define OK(call) do {int ret=(int)(call);if(ret){fprintf(stderr,"FAIL %s code %d line %d\n",#call,ret,__LINE__);exit(2);}} while(0)
template<typename T> T *upload(T* h,size_t count){
    T* d=NULL;OK(cudaMalloc((void**)&d,count*sizeof(T)));
    if(h)OK(cudaMemcpy(d,h,count*sizeof(T),cudaMemcpyHostToDevice));
    return d;
}
#endif
static void require(int pass,const char *msg){if(!pass){fprintf(stderr,"%s\n",msg);exit(3);}}

struct Entry {int i,j; double a;};
int main(int argc,char **argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    require(argc==4,"bench input.mtx keep|drop default|amd|nd|btf|colamd");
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
#ifdef CHECK_INPUT
    memcpy(x,ref,n*8);verify();puts("INPUT_ONLY no GPU timing");
#else
    double cold=now();
    OK(cudaHostRegister(a,m*8,cudaHostRegisterDefault));
    OK(cudaHostRegister(b,n*8,cudaHostRegisterDefault));
    OK(cudaHostRegister(x,n*8,cudaHostRegisterDefault));
    cudaDeviceProp prop;OK(cudaGetDeviceProperties(&prop,0));printf("GPU %s SM=%d cuDSS header=%d\n",prop.name,prop.multiProcessorCount,CUDSS_VERSION);
    require(strstr(prop.name,"H200")!=NULL,"expected H200");
    int *dr=upload(r,n+1),*dj=upload(j,m);
    double *da=upload(a,m),*db=upload(b,n),*dx=upload<double>(NULL,n);
    cudssHandle_t h;cudssConfig_t cfg;cudssData_t data;cudssMatrix_t A,B,X;
    OK(cudssCreate(&h));OK(cudssConfigCreate(&cfg));OK(cudssDataCreate(h,&data));
    if(strcmp(argv[3],"default")){
        int ord=!strcmp(argv[3],"amd")?CUDSS_REORDERING_ALG_AMD:!strcmp(argv[3],"nd")?CUDSS_REORDERING_ALG_NESTED_DISSECTION:!strcmp(argv[3],"btf")?CUDSS_REORDERING_ALG_BTF_COLAMD:!strcmp(argv[3],"colamd")?CUDSS_REORDERING_ALG_COLAMD:-1;
        require(ord>=0,"bad ordering");OK(cudssConfigSet(cfg,CUDSS_CONFIG_REORDERING_ALG,&ord,sizeof(ord)));
    }
    OK(cudssMatrixCreateCsr(&A,n,n,m,dr,NULL,dj,da,MY_I,MY_I,MY_D,CUDSS_MTYPE_GENERAL,CUDSS_MVIEW_FULL,CUDSS_BASE_ZERO));
    OK(cudssMatrixCreateDn(&B,n,1,n,db,MY_D,CUDSS_LAYOUT_COL_MAJOR));
    OK(cudssMatrixCreateDn(&X,n,1,n,dx,MY_D,CUDSS_LAYOUT_COL_MAJOR));
    auto info=[&](){
        int code=-1;size_t bytes=0;OK(cudssDataGet(h,data,CUDSS_DATA_INFO,&code,sizeof(code),&bytes));
        if(code){fprintf(stderr,"INFO=%d\n",code);exit(4);}
    };
    auto execute=[&](int p){OK(cudssExecute(h,p,cfg,data,A,X,B));};
    auto phase=[&](int p){double t=now();execute(p);OK(cudaDeviceSynchronize());double dt=now()-t;info();return dt*1000;};
    auto read=[&](){OK(cudaMemcpy(x,dx,n*8,cudaMemcpyDeviceToHost));};
    OK(cudaDeviceSynchronize());
    double pre=1000*(now()-cold);
    double an=phase(CUDSS_PHASE_ANALYSIS),fac=phase(CUDSS_PHASE_FACTORIZATION),sol=phase(CUDSS_PHASE_SOLVE);
    read();double first=1000*(now()-cold);
    printf("first %.9f %.9f %.9f %.9f %.9f\n",pre,an,fac,sol,first);verify();
    for(int i=-2;i<7;i++){
        double rf=phase(CUDSS_PHASE_REFACTORIZATION),s=phase(CUDSS_PHASE_SOLVE);
        read();verify();
        double t=now();
        execute(CUDSS_PHASE_REFACTORIZATION);execute(CUDSS_PHASE_SOLVE);
        OK(cudaDeviceSynchronize());double resident=1000*(now()-t);info();read();verify();
        t=now();
        OK(cudaMemcpy(da,a,m*8,cudaMemcpyHostToDevice));OK(cudaMemcpy(db,b,n*8,cudaMemcpyHostToDevice));
        execute(CUDSS_PHASE_REFACTORIZATION);execute(CUDSS_PHASE_SOLVE);
        read();double io=1000*(now()-t);info();verify();
        printf("trial %d %.9f %.9f %.9f %.9f\n",i,rf,s,resident,io);
    }
    OK(cudaHostUnregister(a));OK(cudaHostUnregister(b));OK(cudaHostUnregister(x));
    OK(cudssMatrixDestroy(A));OK(cudssMatrixDestroy(B));OK(cudssMatrixDestroy(X));
    OK(cudssDataDestroy(h,data));OK(cudssConfigDestroy(cfg));OK(cudssDestroy(h));
    OK(cudaFree(dr));OK(cudaFree(dj));OK(cudaFree(da));OK(cudaFree(db));OK(cudaFree(dx));
    puts("PASS");
#endif
    return 0;
}
