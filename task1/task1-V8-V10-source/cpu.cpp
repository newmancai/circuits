// CPU latency baseline, also creates independent validation pairs from
// supplied Matrix Market RHS files. All time units are milliseconds.
#include <cstdio>
#include <algorithm>
#include <vector>
#include <cstring>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <ctime>
#include "cktso.h"
using namespace std;
struct Entry {int i,j;double a;};
static void require(bool ok,const char *msg){if(!ok){fprintf(stderr,"FAIL: %s\n",msg);exit(3);}}
#define OK(x) do{auto code=(x);if(code){fprintf(stderr,"FAIL line=%d code=%d %s\n",__LINE__,(int)code,#x);exit(2);}}while(0)
double now(){timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec*1e3+ts.tv_nsec*1.e-6;}
int main(int argc,char**argv){
    setvbuf(stdout,nullptr,_IOLBF,0);
    require(argc==4||argc==6,"cpu matrix.mtx 1..48 <split|fused|pair> [rhs.mtx pairs.bin]");
    const char *file=argv[1],*mode=argv[3],*order="auto";
    int threads=atoi(argv[2]);
    bool gen=!strcmp(mode,"pair"),fused=!strcmp(mode,"fused");
    require(threads>=1&&threads<=96&&((gen&&argc==6&&!getenv("PAIRED_RHS"))||(!gen&&argc==4&&(fused||!strcmp(mode,"split")))),"parameters");
    #include "input.inc"
    ICktSo s=nullptr;int *ip=nullptr;const long long *op=nullptr;
    double begin=now();
    OK(CKTSO_CreateSolver(&s,&ip,&op));
    OK(CKTSO_Analyze(s,false,n,r,j,a,threads));
    double analyzed=now();
    OK(CKTSO_Factorize(s,a,false));
    double factored=now();
    if(gen){
        FILE *f=fopen(argv[4],"rb");require(f&&fgets(line,sizeof(line),f),"RHS header");
        bool dense=strstr(line,"matrix array real general");
        require(dense||strstr(line,"matrix coordinate real general"),"RHS type");
        do {require(fgets(line,sizeof(line),f),"RHS dimensions");} while(line[0]=='%');
        int nr,cols,nz=0;
        require(sscanf(line,"%d%d%d",&nr,&cols,&nz)==(dense?2:3)&&nr==n&&cols>0&&cols<=64,"RHS shape");
        vector<double> all(size_t(cols)*n,0.);
        if(dense){
            for(double &v:all)require(fscanf(f,"%lf",&v)==1&&isfinite(v),"RHS dense");
        }else{
            for(int k=0;k<nz;k++){
                int i,c;double v;
                require(fscanf(f,"%d%d%lf",&i,&c,&v)==3&&i>=1&&i<=n&&c>=1&&c<=cols&&isfinite(v),"RHS coordinate");
                all[size_t(c-1)*n+i-1]+=v;
            }
        }
        fclose(f);
        FILE *out=fopen(argv[5],"wb");require(out,"pair output");
        int head[]={n,cols};require(fwrite(head,4,2,out)==2,"pair header");
        vector<double> dx(n),err(n),best(n);
        for(int col=0;col<cols;col++){
            copy_n(all.data()+size_t(col)*n,n,b);
            OK(CKTSO_Solve(s,b,x,threads==1,false));
            double bestEta=1.e300,bestComp=1.e300;
            int bestStep=-1;
            for(int it=0;it<=3;it++){
                long double rmax=0,bmax=0,xmax=0,comp=0;
                for(int i=0;i<n;i++){
                    require(isfinite(x[i]),"reference finite");
                    long double v=b[i],w=fabsl(b[i]);
                    for(int k=r[i];k<r[i+1];k++){
                        long double p=(long double)a[k]*x[j[k]];v-=p;w+=fabsl(p);
                    }
                    err[i]=double(v);
                    rmax=max(rmax,fabsl(v));comp=max(comp,fabsl(v)/max(1.e-300L,w));
                    bmax=max(bmax,fabsl(b[i]));xmax=max(xmax,fabsl(x[i]));
                }
                double eta=double(rmax/max(1.e-300L,normA*xmax+bmax));
                if(eta<=1.e-10&&(comp<bestComp||(comp==bestComp&&eta<bestEta))){
                    bestStep=it;bestEta=eta;bestComp=double(comp);copy_n(x,n,best.begin());
                }
                if(it==3||comp<1.e-17)break;
                OK(CKTSO_Solve(s,err.data(),dx.data(),threads==1,false));
                for(int i=0;i<n;i++)x[i]+=dx[i];
            }
            printf("pair ix=%d eta=%.10g component=%.10g steps=%d\n",col,bestEta,bestComp,bestStep);
            require(bestStep>=0&&bestEta<=1.e-10,"CPU reference residual");
            require(fwrite(b,8,n,out)==size_t(n)&&fwrite(best.data(),8,n,out)==size_t(n),"write pair");
        }
        require(fclose(out)==0,"pair close");OK(CKTSO_DestroySolver(s));
        printf("PAIRS count=%d\n",cols);
        return 0;
    }
    OK(CKTSO_Solve(s,b,x,threads==1,false));
    double cold=now()-begin;
    printf("ck threads=%d analyze=%.6f factor=%.6f slots=%lld first=%.6f\n",threads,analyzed-begin,factored-analyzed,op[5]+op[6],cold);
    verify();
    vector<double> times;
    for(int it=-2;it<7;it++){
        double t=now(),middle=0.;
        if(fused)OK(CKTSO_RefactorizeAndSolve(s,a,b,x,false));
        else {
            OK(CKTSO_Refactorize(s,a));middle=now();
            OK(CKTSO_Solve(s,b,x,threads==1,false));
        }
        double stop=now();verify();
        printf("trial %d rf=%.6f tri=%.6f total=%.6f\n",it,fused?0.:middle-t,fused?0.:stop-middle,stop-t);
        if(it>=0)times.push_back(stop-t);
    }
    OK(CKTSO_DestroySolver(s));
    sort(times.begin(),times.end());
    printf("PASS cpu=%s threads=%d first=%.6f total=%.6f proxy=%.6f\n",mode,threads,cold,times[3],times[3]+0.005*cold);
}
