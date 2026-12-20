#include <cstdio>
#include <algorithm>
#include <vector>
#include <numeric>
#include <cstring>
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <ctime>
#include <future>
#include "cktso.h"
using namespace std;
struct Entry {int i,j;double a;};
static void require(bool ok,const char *msg){if(!ok){fprintf(stderr,"FAIL: %s\n",msg);exit(3);}}
#define OK(x) do{auto code=(x);if(code){fprintf(stderr,"FAIL line=%d code=%d %s\n",__LINE__,(int)code,#x);exit(2);}}while(0)
double now(){timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec*1e3+ts.tv_nsec*1.e-6;}
#include "planner.h"
#ifndef INSPECT
#include "engine.cuh"
#endif
int main(int argc,char**argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    require(argc>=3,"./solver matrix.mtx 5|6|7 [ordering] [tail length] [threshold] [repeats] [static|perturb|scaled]");
    const char *file=argv[1],*mode=argv[2],*order=argc>3?argv[3]:"auto",*seq=argc>7?argv[7]:"static";
    int version=atoi(mode),tail=argc>4?atoi(argv[4]):2048,thr=argc>5?atoi(argv[5]):48,trials=argc>6?atoi(argv[6]):7;
    require(version>=5&&version<=7&&tail>=0&&thr>=2&&trials>0&&trials%2,"parameters");
    bool scaled=!strcmp(seq,"scaled"),perturb=!strcmp(seq,"perturb");
    require(scaled||perturb||!strcmp(seq,"static"),"input sequence");
    #include "input.inc"
    int threads=getenv("FRONT_THREADS")?atoi(getenv("FRONT_THREADS")):16;
    double begin=now();
#ifndef INSPECT
    future<void> cudaInit=async(launch::async,[](){OK(cudaSetDevice(0));OK(cudaFree(nullptr));});
#endif
    int ord=atoi(order);
    if(version==7&&(!strcmp(order,"auto")||!strcmp(order,"reuse"))){
        int holes=0,maxrow=0;
        for(int i=0;i<n;i++){
            maxrow=max(maxrow,r[i+1]-r[i]);
            int z=lower_bound(j+r[i],j+r[i+1],i)-j;
            holes+=z==r[i+1]||j[z]!=i||a[z]==0.;
        }
        // Input-only rule. High diagonal deficiency favors a larger irregular tail.
        bool fragile=holes>n/5,grid=sym&&maxrow<=16;
        ord=fragile?3:(grid||!strcmp(order,"reuse"))?9:6;
        tail=fragile?min(n,6144):0;
        thr=grid?16:8;
        printf("routing policy=%s zero_diag=%d maxrow=%d order=%d tail=%d\n",order,holes,maxrow,ord,tail);
    }
    ICktSo s;int *ip;const long long *op;
    OK(CKTSO_CreateSolver(&s,&ip,&op));
    ip[2]=ord;
    OK(CKTSO_Analyze(s,false,n,r,j,a,threads));
    double ana=now();
    OK(CKTSO_Factorize(s,a,getenv("FAST")!=nullptr));OK(CKTSO_SortFactors(s,true));
    double fac=now();
    Plan plan;
    plan.create(n,r,j,s,op,version,thr,tail,
#ifdef INSPECT
                false);
#else
                true);
#endif
    double made=now();
    printf("frontend analyze_ms=%.6f factor_ms=%.6f plan_ms=%.6f\n",ana-begin,fac-ana,made-fac);
#ifndef INSPECT
    cudaInit.get();
    #include "test.inc"
#endif
    OK(CKTSO_DestroySolver(s));
}
