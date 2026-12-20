// Same CSR input, deterministic RHS and numerical gates as the original H200 cuDSS study.
#include <algorithm>
#include <vector>
#include <future>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cmath>
#include <cstring>
#include <time.h>
#include "cktso.h"
#include "cktso-gpu.h"
using namespace std;
static double now(){timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec*1e-6;}
static void require(bool yes,const char *msg){if(!yes){fprintf(stderr,"FAIL %s\n",msg);exit(3);}}
#define OK(call) do{int ret=(int)(call);if(ret){fprintf(stderr,"FAIL %s code=%d line=%d\n",#call,ret,__LINE__);exit(2);}}while(0)
struct Entry{int i,j;double a;};
extern "C" {
int build(int,const int*,const int*,const int*,const int*,const int*,const int*,const int*,const int*,int*,int*,int*,int*,int*,int*,int*,int*,int,int64_t*,int);
int replay(int,const int*,const int*,const int*,const int*,const int*,const int*,const int*,const int*,const double*,const double*,double*,double*,double*,int*,int,double);
}
#ifdef WITH_CUDA
#include "device.cuh"
#endif
double median(vector<double> v){sort(v.begin(),v.end());return v.at(v.size()/2);}
int main(int argc,char **argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    require(argc>=3,"run matrix.mtx cpu|vendor|host|gpu|search|dots|rank|auto|levels [thread count] [order] [trials] [static|scaled|perturb]");
    const char *file=argv[1],*mode=argv[2],*order=argc>4?argv[4]:"0";
    int threads=argc>3?atoi(argv[3]):16,trials=argc>5?atoi(argv[5]):7;
    const char *seq=argc>6?argv[6]:"static";
    require(trials>0 && trials%2==1 && threads>0,"trial or thread count");
    bool cpu=!strcmp(mode,"cpu"),vendor=!strcmp(mode,"vendor"),host=!strcmp(mode,"host"),search=!strcmp(mode,"search");
    bool levels=!strcmp(mode,"levels");
    bool scalar=!strcmp(mode,"dots"),route=!strcmp(mode,"auto")||levels;
    bool rankmap=!strcmp(mode,"rank");
    bool gpu=search||!strcmp(mode,"gpu")||scalar||route||rankmap;
    require(cpu||vendor||host||gpu,"invalid mode");
    bool scaled=!strcmp(seq,"scaled"),perturb=!strcmp(seq,"perturb");
    require(scaled||perturb||!strcmp(seq,"static"),"bad sequence");
#ifndef WITH_CUDA
    require(!gpu,"rebuild with CUDA");
#endif
#include "input.inc"
    ICktSo s=nullptr;int *ip=nullptr;const long long *op=nullptr;
    ICktSoGpu acc=nullptr;int *ig=nullptr;const long long *og=nullptr;
    vector<int> rr,dd,cc,src,edge,extra,lev,rev,p,q,pos;
    vector<double> work,y;
#ifdef WITH_CUDA
    Device dev;
#endif
    double start=now();
#ifdef WITH_CUDA
    future<void> startup;
    if(route||rankmap)startup=async(launch::async,[](){OK(cudaSetDevice(0));OK(cudaFree(nullptr));});
#endif
    OK(CKTSO_CreateSolver(&s,&ip,&op));ip[2]=atoi(order);
    OK(CKTSO_Analyze(s,false,n,r,j,a,threads));
    double analysis=now();
    OK(CKTSO_Factorize(s,a,false));double factor=now();
    if(vendor||gpu||host)OK(CKTSO_SortFactors(s,true));
    if(vendor){
        OK(CKTSO_CreateGpuAccelerator(&acc,&ig,&og,0));
        OK(CKTSO_InitializeGpuAccelerator(acc,s));
    }else if(gpu||host){
        require(op[5]>0 && op[6]>=0 && op[5]+op[6]<INT32_MAX/4,"index bounds");
        int nl=op[5],nu=op[6],nn=nl+nu;
        vector<size_t> lp(n+1),up(n+1);
        vector<int> li(nl),ui(nu),ll(n+1),uu(n+1);
        p.resize(n);q.resize(n);
        OK(CKTSO_ExtractFactors(s,lp.data(),li.data(),NULL,up.data(),ui.data(),NULL,p.data(),q.data(),NULL,NULL));
        for(int i=0;i<=n;i++){ll[i]=lp[i];uu[i]=up[i];}
        require(ll[n]==nl && uu[n]==nu,"factor counts");
        rr.resize(n+1);dd.resize(n);cc.resize(nn);src.resize(nn);lev.resize(n);rev.resize(n);
        edge.resize(nl);extra.resize(4*nl);
        int64_t stats[6]={};
        OK(build(n,r,j,ll.data(),li.data(),uu.data(),ui.data(),p.data(),q.data(),rr.data(),dd.data(),
            cc.data(),src.data(),edge.data(),lev.data(),rev.data(),extra.data(),extra.size(),stats,host));
        extra.resize(stats[4]);
        printf("plan nnz=%d pairs=%ld single=%ld runs=%ld indirect=%ld map_bytes=%zu depth_l=%d depth_u=%d\n",
            nn,stats[0],stats[1],stats[2],stats[3],4*(edge.size()+extra.size()),
            *max_element(lev.begin(),lev.end())+1,*max_element(rev.begin(),rev.end())+1);
        if(host){work.resize(nn);y.resize(n);pos.resize(n);}
#ifdef WITH_CUDA
        if(startup.valid())startup.get();
        if(route)scalar=(stats[0]+nl<=8000000);
        require(!scalar||stats[0]+nl<=16000000,"expanded dependency budget exceeded");
        if(gpu)dev.init(n,m,rr,dd,cc,src,edge,extra,p,q,lev,rev,search,scalar,rankmap||(route&&!scalar),levels);
#endif
    }
    double ready=now();
    auto run=[&](bool io){
        if(cpu){OK(CKTSO_Refactorize(s,a));OK(CKTSO_Solve(s,b,x,threads==1,false));}
        else if(vendor){OK(CKTSO_GpuRefactorize(acc,a));OK(CKTSO_GpuSolve(acc,b,x,false));}
        else if(host){OK(replay(n,rr.data(),dd.data(),cc.data(),src.data(),edge.data(),extra.data(),p.data(),q.data(),
            a,b,x,work.data(),y.data(),pos.data(),1,1.e-30));}
#ifdef WITH_CUDA
        else dev.run(a,b,x,io);
#endif
    };
    run(true);double first=now()-start;
    printf("timing analyze=%.6f first_factor=%.6f prepare=%.6f first=%.6f\n",analysis-start,factor-analysis,ready-factor,first);
    verify();
    vector<double> orig(a,a+m),xref(ref,ref+n),walls,res;
    if(host){
        vector<double> expected(x,x+n);
        OK(replay(n,rr.data(),dd.data(),cc.data(),src.data(),edge.data(),extra.data(),p.data(),q.data(),
            a,b,x,work.data(),y.data(),pos.data(),0,1.e-30));
        require(!memcmp(x,expected.data(),8*n),"packed vs direct address mismatch");
        puts("AUDIT_PASS");
    }
    for(int it=-2;it<trials;++it){
        if(scaled||perturb){
            uint32_t seed=uint32_t(it+4)*2654435761u;
            for(int i=0;i<n;i++)ref[i]=xref[i]*(1.+((seed^(i*2246822519u))%31)*.0001);
            normA=normb=0;
            for(int i=0;i<n;i++){
                double sum=0;b[i]=0;
                for(int t=r[i];t<r[i+1];t++){
                    double mul=scaled?ldexp(1.,int((seed+uint32_t(i))%5)-2+int((seed+uint32_t(j[t]))%3)-1):
                        1.+(int(((seed^(t*2246822519u))>>20)&255)-127)*1.e-10;
                    a[t]=orig[t]*mul;sum+=fabs(a[t]);b[i]+=a[t]*ref[j[t]];
                }
                normA=fmax(normA,sum);normb=fmax(normb,fabs(b[i]));
            }
        }
        double t=now();run(true);double wall=now()-t;verify();
        if(it>=0)walls.push_back(wall);
#ifdef WITH_CUDA
        if(gpu){
            t=now();run(false);double dt=now()-t;dev.read(x);verify();
            if(it>=0)res.push_back(dt);
        }
#endif
        printf("trial %d io=%.6f resident=%.6f\n",it,wall,res.empty()?-1.:res.back());
    }
#ifdef WITH_CUDA
    if(gpu){
        dev.probe(a,b,x);
        verify();
    }
#endif
    if(vendor)OK(CKTSO_DestroyGpuAccelerator(acc));
    OK(CKTSO_DestroySolver(s));
    double io=median(walls);
    printf("PASS mode=%s seq=%s threads=%d first=%.6f io=%.6f resident=%.6f proxy=%.6f\n",
           mode,seq,threads,first,io,res.empty()?-1.:median(res),io+.005*first);
}
