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
#ifdef NO_CKTSO
#define FRONT_ONLY
#else
#include "cktso.h"
#endif
using namespace std;
struct Entry {int i,j;double a;};
static void require(bool ok,const char *msg){if(!ok){fprintf(stderr,"FAIL: %s\n",msg);exit(3);}}
#define OK(x) do{auto code=(x);if(code){fprintf(stderr,"FAIL line=%d code=%d %s\n",__LINE__,(int)code,#x);exit(2);}}while(0)
double now(){timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec*1e3+ts.tv_nsec*1.e-6;}
#include "planner.h"
#include "order.h"
#include "pivot.h"
#include "assignment.h"
#ifndef INSPECT
#include "engine.cuh"
#endif
int main(int argc,char**argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    require(argc>=3,"./solver matrix.mtx 5..10 [auto|scc|amd|metis|sccnd|red|rednd|unpeeled|CKTSO id] [tail] [threshold] [repeats] [static|perturb|scaled]");
    const char *file=argv[1],*mode=argv[2],*order=argc>3?argv[3]:"auto",*seq=argc>7?argv[7]:"static";
    int version=atoi(mode),tail=argc>4?atoi(argv[4]):2048,thr=argc>5?atoi(argv[5]):48,trials=argc>6?atoi(argv[6]):7;
    require(version>=5&&version<=10&&tail>=0&&thr>=2&&trials>0&&trials%2,"parameters");
    bool scaled=!strcmp(seq,"scaled"),perturb=!strcmp(seq,"perturb");
    require(scaled||perturb||!strcmp(seq,"static"),"input sequence");
    require(!getenv("PAIRED_RHS")||(!scaled&&!perturb),"supplied RHS is static");
    #include "input.inc"
    int threads=getenv("FRONT_THREADS")?atoi(getenv("FRONT_THREADS")):16;
    double begin=now();
#ifndef INSPECT
    future<void> cudaInit=async(launch::async,[](){OK(cudaSetDevice(0));OK(cudaFree(nullptr));});
#endif
    int ord=atoi(order);
    bool adaptTail=false,largeCore=false;
#ifdef NO_CKTSO
    bool openOrder=true;
    require(version==10,"standalone build supports version 10");
#else
    bool openOrder=!strcmp(order,"open");
#endif
    bool automatic=!strcmp(order,"auto")||!strcmp(order,"reuse")||!strcmp(order,"open");
    if(version>=7&&automatic){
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
        if(version>=10){
            // Features only. No file-name or reference-solution access.
            // Sparse high-degree hub rows and diagonal deficiency are different
            // problems: do not force both through a symmetric separator tree.
            thr=8;tail=0;
            largeCore=fragile&&n>=400000;
            if(largeCore){order="rednd";tail=4096;}
            else if(fragile&&n>30000){order="red";tail=n>=64000?1280:1024;}
            else if(n<12000)order="red";
            else if(n>=300000&&maxrow>n/5&&m<5LL*n)order="amd";
            else if(openOrder){order=sym?"rednd":"amd";adaptTail=true;}
            else {
                ord=(grid||n<80000||!strcmp(order,"reuse"))?9:6;
                order="frozen";adaptTail=true;
            }
        }else if(version>=8&&fragile&&n>30000){
            order=version==8||n<64000?"scc":"red";
            tail=n<64000?512:version==8?3072:2048;
        }else if(version>=8&&n>=30000){
            order="frozen";
        }else order="classic";
        printf("routing policy=%s zero_diag=%d maxrow=%d order=%d tail=%d\n",order,holes,maxrow,ord,tail);
    }
    bool frozen=version>=8&&!strncmp(order,"frozen",6);
    if(frozen&&order[6])ord=atoi(order+6);
    bool custom=version>=8&&(frozen||!strcmp(order,"amd")||!strcmp(order,"metis")||
        !strcmp(order,"scc")||!strcmp(order,"sccnd")||!strcmp(order,"red")||
        !strcmp(order,"rednd")||!strcmp(order,"unpeeled"));
    require(custom||!strcmp(order,"classic")||(*order>='0'&&*order<='9'),"unknown policy");
    const char *selector=getenv("MATCHING");
    int mtype=selector?(!strcmp(selector,"ck")?0:!strcmp(selector,"dual")?1:!strcmp(selector,"identity")?2:-1):(version>=10);
    if(frozen)mtype=0;
    require(mtype>=0,"MATCHING must be ck, dual or identity");
    ICktSo s=nullptr;int local[16]={};int *ip=local;const long long *op=nullptr;
#ifndef NO_CKTSO
    if(!custom||mtype==0){OK(CKTSO_CreateSolver(&s,&ip,&op));}
#else
    require(custom&&mtype!=0,"CKTSO order not available in NO_CKTSO build");
#endif
    double ana,fac;
    HybridPattern d;
    vector<double> columnFactors,scaledA;
    int equilibrate=tune("EQUIL",0);
    require(equilibrate>=0&&equilibrate<=2,"EQUIL");
    const double *pivotValues=a;
    auto useDual=[&](const WeightedMatching&wm){
        if(!equilibrate)return;
        columnFactors.resize(n);scaledA.resize(m);
        // Subtract a common offset before exponentiating. Dynamic row
        // normalization will cancel this scalar and is recomputed on device.
        double center=(*min_element(wm.v.begin(),wm.v.end())+*max_element(wm.v.begin(),wm.v.end()))*.5;
        for(int i=0;i<n;i++){
            double w=max(-256.,min(256.,wm.v[i]-center));
            columnFactors[i]=equilibrate==2?ldexp(1.,int(nearbyint(w/log(2.)))):exp(w);
        }
        for(int k=0;k<m;k++)scaledA[k]=a[k]*columnFactors[j[k]];
        pivotValues=scaledA.data();
        printf("equilibrate mode=%d min=%g max=%g\n",equilibrate,*min_element(columnFactors.begin(),columnFactors.end()),*max_element(columnFactors.begin(),columnFactors.end()));
    };
    if(custom){
        vector<int> match(n);
#ifndef NO_CKTSO
        if(frozen){
            d.p.resize(n);d.q.resize(n);ip[2]=ord;
            OK(CKTSO_Analyze2(s,false,n,r,j,a,threads,d.p.data(),d.q.data(),nullptr,nullptr));
        }else if(mtype==0){
            vector<int> pp(n),qq(n);
            ip[2]=tune("MATCH_ORD",3);
            OK(CKTSO_Analyze2(s,false,n,r,j,a,threads,pp.data(),qq.data(),nullptr,nullptr));
            for(int i=0;i<n;i++)match[pp[i]]=qq[i];
        }else
#endif
        if(mtype==1){
            WeightedMatching wm;
            require(wm.solve(n,r,j,a,match,getenv("AUDIT")!=nullptr),"no transversal on nonzero coefficients");
            useDual(wm);
        }else iota(match.begin(),match.end(),0);
        if(equilibrate&&columnFactors.empty()){
            WeightedMatching wm;vector<int> secondary;
            require(wm.solve(n,r,j,a,secondary,true),"no scaling");
            useDual(wm);
        }
        double tm=now();
        DirectedOrdering ord2;
        if(!frozen)ord2.make(n,r,j,match,order,tune("LIMIT",largeCore?144:100),tune("KIND",3),d.p,d.q,tail,thr,
                              version>=10&&automatic&&n>30000);
        ana=now();
        double tol=getenv("PIVOT_TOL")?atof(getenv("PIVOT_TOL")):1.e-4;
        long long terms=getenv("QUOTA")?atoll(getenv("QUOTA")):largeCore?100000000LL:25000000LL;
        require(d.checked(n,r,j,pivotValues,terms,tol,tune("SYMBOLIC_BUDGET",version>=10?155000000:48000000)),"symbolic/pivot guard");
        if(adaptTail)tail=d.work>=100000000LL?min(1280,n):0;
        fac=now();
        printf("custom matcher=%d match_ms=%.5f order_ms=%.5f symbolic_ms=%.5f tol=%g quota=%lld\n",mtype,tm-begin,ana-tm,fac-ana,tol,terms);
    }else{
#ifndef NO_CKTSO
        ip[2]=ord;
        OK(CKTSO_Analyze(s,false,n,r,j,a,threads));
        ana=now();
        OK(CKTSO_Factorize(s,a,getenv("FAST")!=nullptr));OK(CKTSO_SortFactors(s,true));
        fac=now();
#else
        require(false,"no classic ordering");return 3;
#endif
    }
    Plan plan;
    plan.create(n,r,j,s,op,version,thr,tail,
#ifdef INSPECT
                false,custom?&d:nullptr);
#else
                true,custom?&d:nullptr);
#endif
    double made=now();
    printf("frontend analyze_ms=%.6f factor_ms=%.6f plan_ms=%.6f\n",ana-begin,fac-ana,made-fac);
    if(getenv("DUMP_PERM")){
        FILE *perm=fopen(getenv("DUMP_PERM"),"wb");require(perm!=nullptr,"perm output");
        require(fwrite(plan.p.data(),4,n,perm)==size_t(n)&&fwrite(plan.q.data(),4,n,perm)==size_t(n),"perm size");
        fclose(perm);
    }
#ifndef INSPECT
    cudaInit.get();
    bool rescue=false;
    for(;;){
        try{
            #include "test.inc"
            break;
        }catch(const Replan&f){
            // Never use the manufactured answer to trigger recovery. Only a
            // device pivot or nonfinite status from the first solve is eligible.
            require(!rescue,"second pivot failure");
            rescue=true;double again=now();
            printf("retry pivot=%d spent=%.6f\n",f.pivot,again-begin);
            d=HybridPattern{};d.p.swap(plan.p);d.q.swap(plan.q);plan=Plan{};
            double tol=getenv("RETRY_TOL")?atof(getenv("RETRY_TOL")):.01;
            long long cap=getenv("RETRY_QUOTA")?atoll(getenv("RETRY_QUOTA")):6000000000LL;
            require(d.checked(n,r,j,pivotValues,cap,tol,155000000),"retry symbolic fail");
            plan.create(n,r,j,s,op,version,thr,tail,true,&d);
            made=now();
            printf("replanned elapsed=%.6f tol=%g prefix=%d swaps=%d\n",made-again,tol,d.prefix,d.swapped);
        }
    }
#endif
#ifndef NO_CKTSO
    if(s){OK(CKTSO_DestroySolver(s));}
#endif
}
