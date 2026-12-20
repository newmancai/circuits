#include <cstdio>
#include <algorithm>
#include <vector>
#include <numeric>
#include <cmath>
#include <cstring>
#include <ctime>
#include <climits>
#include <cstdint>
#include <cstdlib>
#include <omp.h>
using namespace std;
struct Entry{int i,j;double a;};
static void require(bool b,const char *s){if(!b){fprintf(stderr,"FAIL %s\n",s);exit(3);}}
static double now(){timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec*1.e3+ts.tv_nsec*1.e-6;}
#include "order.h"
#include "pivot.h"
#include "assignment.h"
#include "plan.h"
int main(int argc,char **argv){
    setvbuf(stdout,nullptr,_IOLBF,0);
    require(argc==5,"small file threads ordering sequence");
    const char *file=argv[1],*order=argv[3],*mode="cpu";
    int nt=atoi(argv[2]);require(nt>=1&&nt<=48,"threads");
    bool perturb=!strcmp(argv[4],"perturb"),scaled=!strcmp(argv[4],"scaled");
    require(perturb||scaled||!strcmp(argv[4],"static"),"sequence");
    #include "input.inc"
    double t0=now();
    omp_set_num_threads(nt);omp_set_dynamic(0);
    require(n<90000&&m<1300000,"CPU fast path envelope");
    vector<int> match;
    WeightedMatching wm;
    require(wm.solve(n,r,j,a,match),"weighted matching");
    HybridPattern d;DirectedOrdering graph;
    graph.make(n,r,j,match,order,100,3,d.p,d.q);
    double analysis=now()-t0;
    require(d.checked(n,r,j,a,45000000,1.e-4,9000000),"symbolic");
    HostLU cpu;
    cpu.prepare(n,r,j,d,nt);
    double t=now();
    cpu.apply<false>(a,b,x);
    double first=now()-t0;
    printf("front threads=%d policy=%s first=%.7f analyze=%.7f numeric=%.7f\n",nt,order,first,analysis,first-(t-t0));
    verify();
    vector<double> values(a,a+m),truth(ref,ref+n),times;
    for(int it=-2;it<7;it++){
        if(scaled||perturb){
            uint32_t seed=uint32_t(it+4)*2654435761u;
            for(int i=0;i<n;i++)ref[i]=truth[i]*(1.+((seed^(i*2246822519u))%31)*.0001);
            normA=normb=0;
            for(int i=0;i<n;i++){
                double sum=0;b[i]=0;
                for(int k=r[i];k<r[i+1];k++){
                    double mul=scaled?ldexp(1.,int((seed+uint32_t(i))%5)-2+int((seed+uint32_t(j[k]))%3)-1):
                        1.+(int(((seed^(k*2246822519u))>>20)&255)-127)*1.e-10;
                    a[k]=values[k]*mul;sum+=fabs(a[k]);b[i]+=a[k]*ref[j[k]];
                }
                normA=max(normA,sum);normb=max(normb,abs(b[i]));
            }
        }
        double start=now();cpu.apply<false>(a,b,x);double elapsed=now()-start;
        verify();if(it>=0)times.push_back(elapsed);
        printf("ctrial i=%d ms=%.9f\n",it,elapsed);
    }
    // Ensure the stored factors support an unrelated second RHS without a
    // refactorization. Deliberately done outside refactor+solve timing.
    for(int i=0;i<n;i++)ref[i]=.25+((uint32_t)i*1664525u+1013904223u)/4294967296.;
    normb=0.;
    for(int i=0;i<n;i++){
        b[i]=0.;for(int k=r[i];k<r[i+1];k++)b[i]+=a[k]*ref[j[k]];
        normb=max(normb,abs(b[i]));
    }
    t=now();cpu.apply<true>(a,b,x);double tri=now()-t;
    verify();
    sort(times.begin(),times.end());
    printf("SMALL_PASS first=%.7f io=%.7f additional=%.7f proxy=%.7f\n",first,times[3],tri,times[3]+.005*first);
}
