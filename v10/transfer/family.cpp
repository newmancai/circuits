// Single H200, general CSR (symmetric inputs expanded), one deterministic RHS.
#include <algorithm>
#include <cmath>
#include <vector>
#include <numeric>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <math.h>
#include <string.h>
#ifndef CHECK_INPUT
#include <time.h>
#include <cuda_runtime.h>
#include <cuda_profiler_api.h>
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
static int streamAlloc(void*,void **p,size_t sz,cudaStream_t stream){
    return int(cudaMallocAsync(p,sz,stream));
}
static int streamFree(void*,void *p,size_t,cudaStream_t stream){
    return int(cudaFreeAsync(p,stream));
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
    require(sscanf(line,"%d%d%d",&n,&nc,&total)==3&&n==nc&&n>0&&n<2000000&&total>0&&total<12000000,"size");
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
    #include "paired.inc"
    auto verify=[&](){
        double res=0,xmax=0,err=0,den=0,component=0;
        for(int i=0;i<n;i++){
            require(isfinite(x[i]),"nonfinite solution");double v=-b[i],w=fabs(b[i]);
            for(int k=r[i];k<r[i+1];k++){double p=a[k]*x[j[k]];v+=p;w+=fabs(p);}
            require(isfinite(v)&&isfinite(w),"nonfinite residual");
            res=fmax(res,fabs(v));xmax=fmax(xmax,fabs(x[i]));component=fmax(component,fabs(v)/fmax(1e-300,w));
            err+=(x[i]-ref[i])*(x[i]-ref[i]);den+=ref[i]*ref[i];
        }
        double eta=res/fmax(1e-300,normA*xmax+normb),rel=sqrt(err/fmax(1.e-300,den));
        printf("eta=%.8g rel2=%.8g component=%.8g\n",eta,rel,component);
        require(eta<=1e-10 && rel<=1e-6,"numerical check failed");
    };
#ifdef CHECK_INPUT
    memcpy(x,ref,n*8);verify();puts("INPUT_ONLY no GPU timing");
#else
    // Separate diagnostic only. P,Q are genuine solver outputs. Do not
    // charge cuDSS for computing or applying this external ordering.
    const char *permfile=getenv("EXTERN_PQ");
    if(permfile){
        std::vector<int> p(n),q(n),iq(n,-1),check(n),ptr(n+1),col(m);
        std::vector<double> vals(m),br(n),xr(n);
        FILE *in=fopen(permfile,"rb");require(in!=NULL,"permutation input");
        require(fread(p.data(),4,n,in)==size_t(n)&&fread(q.data(),4,n,in)==size_t(n)&&fgetc(in)==EOF,"permutation length");
        fclose(in);
        for(int i=0;i<n;i++){
            require(p[i]>=0&&p[i]<n&&q[i]>=0&&q[i]<n&&!check[p[i]]&&iq[q[i]]<0,"permutation validity");
            check[p[i]]=1;iq[q[i]]=i;
        }
        int nz=0;std::vector<std::pair<int,double>> row;
        for(int i=0;i<n;i++){
            row.clear();
            for(int k=r[p[i]];k<r[p[i]+1];k++)row.emplace_back(iq[j[k]],a[k]);
            std::sort(row.begin(),row.end());
            for(auto z:row){col[nz]=z.first;vals[nz++]=z.second;}
            ptr[i+1]=nz;br[i]=b[p[i]];xr[i]=ref[q[i]];
        }
        std::copy(ptr.begin(),ptr.end(),r);std::copy(col.begin(),col.end(),j);
        std::copy(vals.begin(),vals.end(),a);std::copy(br.begin(),br.end(),b);std::copy(xr.begin(),xr.end(),ref);
        printf("external_PQ=%s offline_reorder_excluded=1\n",permfile);
    }
    double cold=now();
    OK(cudaHostRegister(a,m*8,cudaHostRegisterDefault));
    OK(cudaHostRegister(b,n*8,cudaHostRegisterDefault));
    OK(cudaHostRegister(x,n*8,cudaHostRegisterDefault));
    cudaDeviceProp prop;OK(cudaGetDeviceProperties(&prop,0));printf("GPU %s SM=%d cuDSS header=%d\n",prop.name,prop.multiProcessorCount,CUDSS_VERSION);
    require(strstr(prop.name,"H200")!=NULL,"expected H200");
    int *dr=upload(r,n+1),*dj=upload(j,m);
    double *da=upload(a,m),*db=upload(b,n),*dx=upload<double>(NULL,n);
    cudssHandle_t h;cudssConfig_t cfg;cudssData_t data;cudssMatrix_t A,B,X;
    bool graph=getenv("CUDSS_GRAPH")!=nullptr;
    cudaStream_t stream=nullptr;
    cudaGraphExec_t captured=nullptr;
    cudssDeviceMemHandler_t mem{};
    OK(cudssCreate(&h));
    if(graph){
        OK(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
        mem.device_alloc=streamAlloc;mem.device_free=streamFree;
        strcpy(mem.name,"stream allocations");
        OK(cudssSetStream(h,stream));OK(cudssSetDeviceMemHandler(h,&mem));
    }
    OK(cudssConfigCreate(&cfg));OK(cudssDataCreate(h,&data));
    if(permfile){
        std::vector<int> id(n);std::iota(id.begin(),id.end(),0);
        int match=CUDSS_MATCHING_ALG_NONE;
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_MATCHING_ALG,&match,sizeof(match)));
        OK(cudssDataSet(h,data,CUDSS_DATA_USER_PERM,id.data(),n*sizeof(int)));
    }
    #include "options.inc"
    if(const char *s=getenv("FAMILY")){
        int f=!strcmp(s,"multi")?CUDSS_FACTORIZATION_ALG_MULTIBLOCK:CUDSS_FACTORIZATION_ALG_GENERAL;
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_FACTORIZATION_ALG,&f,sizeof(f)));
        printf("factor policy=%s code=%d\n",s,f);
    }
    if(getenv("NOMATCH")){
        int ma=CUDSS_MATCHING_ALG_NONE;
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_MATCHING_ALG,&ma,sizeof(ma)));
        puts("matching none");
    }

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
    auto read=[&](){
        OK(cudaMemcpyAsync(x,dx,n*8,cudaMemcpyDeviceToHost,stream));
        OK(cudaStreamSynchronize(stream));
    };
    auto fused=[&](){
        if(captured)OK(cudaGraphLaunch(captured,stream));
        else{execute(CUDSS_PHASE_REFACTORIZATION);execute(CUDSS_PHASE_SOLVE);}
    };
    OK(cudaDeviceSynchronize());
    double pre=1000*(now()-cold);
    double an=phase(CUDSS_PHASE_ANALYSIS),fac=phase(CUDSS_PHASE_FACTORIZATION),sol=phase(CUDSS_PHASE_SOLVE);
    read();
    double graphStart=now();
    if(graph){
        cudaGraph_t work;
        OK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
        fused();
        OK(cudaStreamEndCapture(stream,&work));
        OK(cudaGraphInstantiate(&captured,work,0ULL));OK(cudaGraphDestroy(work));
    }
    double first=1000*(now()-cold);
    printf("graph enabled=%d capture_ms=%.6f\n",int(graph),graph?1000*(now()-graphStart):0.);
    if(getenv("CUDSS_DETAILS")){
        int64_t nnz=-1;size_t written=0;
        int rc=cudssDataGet(h,data,CUDSS_DATA_LU_NNZ,&nnz,sizeof(nnz),&written);
        printf("library rc=%d factor_slots=%lld bytes=%zu\n",rc,(long long)nnz,written);
        if(permfile){
            for(auto key:{CUDSS_DATA_PERM_REORDER_ROW,CUDSS_DATA_PERM_REORDER_COL}){
                std::vector<int> p(n,-1);size_t size=0;
                int status=cudssDataGet(h,data,key,p.data(),n*sizeof(int),&size);
                int changed=0;for(int k=0;k<n;k++)changed+=p[k]!=k;
                printf("reorder key=%d status=%d changed=%d bytes=%zu\n",int(key),status,changed,size);
            }
        }
    }
    printf("first %.9f %.9f %.9f %.9f %.9f\n",pre,an,fac,sol,first);verify();
    const char *seq=getenv("SEQUENCE");
    const bool profile=getenv("PROFILE_ONE")!=nullptr;
    bool scaled=seq&&!strcmp(seq,"scaled"),perturb=seq&&!strcmp(seq,"perturb");
    require(!seq||scaled||perturb||!strcmp(seq,"static"),"sequence");
    require(!(scaled||perturb)||(!permfile&&!getenv("PAIRED_RHS")),"sequence conflict");
    std::vector<double> orig(a,a+m),xref(ref,ref+n);
    if(seq)printf("sequence seq=%s\n",seq);
    for(int i=-2;i<7;i++){
        if(scaled||perturb){
            uint32_t seed=uint32_t(i+4)*2654435761u;
            for(int row=0;row<n;row++)ref[row]=xref[row]*(1.+((seed^(row*2246822519u))%31)*.0001);
            normA=normb=0;
            for(int row=0;row<n;row++){
                double sum=0;b[row]=0;
                for(int k=r[row];k<r[row+1];k++){
                    double mul=scaled?ldexp(1.,int((seed+uint32_t(row))%5)-2+int((seed+uint32_t(j[k]))%3)-1):
                        1.+(int(((seed^(k*2246822519u))>>20)&255)-127)*1.e-10;
                    a[k]=orig[k]*mul;sum+=fabs(a[k]);b[row]+=a[k]*ref[j[k]];
                }
                normA=fmax(normA,sum);normb=fmax(normb,fabs(b[row]));
            }
            OK(cudaMemcpyAsync(da,a,m*8,cudaMemcpyHostToDevice,stream));
            OK(cudaMemcpyAsync(db,b,n*8,cudaMemcpyHostToDevice,stream));
            OK(cudaStreamSynchronize(stream));
        }
        double rf=phase(CUDSS_PHASE_REFACTORIZATION),s=phase(CUDSS_PHASE_SOLVE);
        read();verify();
        if(i==0&&profile)OK(cudaProfilerStart());
        double t=now();
        fused();
        OK(cudaStreamSynchronize(stream));double resident=1000*(now()-t);
        if(i==0&&profile)OK(cudaProfilerStop());
        info();read();verify();
        t=now();
        OK(cudaMemcpyAsync(da,a,m*8,cudaMemcpyHostToDevice,stream));OK(cudaMemcpyAsync(db,b,n*8,cudaMemcpyHostToDevice,stream));
        fused();
        read();double io=1000*(now()-t);info();verify();
        printf("trial %d %.9f %.9f %.9f %.9f\n",i,rf,s,resident,io);
    }
    OK(cudaHostUnregister(a));OK(cudaHostUnregister(b));OK(cudaHostUnregister(x));
    if(captured)OK(cudaGraphExecDestroy(captured));
    OK(cudssMatrixDestroy(A));OK(cudssMatrixDestroy(B));OK(cudssMatrixDestroy(X));
    OK(cudssDataDestroy(h,data));OK(cudssConfigDestroy(cfg));OK(cudssDestroy(h));
    if(stream)OK(cudaStreamDestroy(stream));
    OK(cudaFree(dr));OK(cudaFree(dj));OK(cudaFree(da));OK(cudaFree(db));OK(cudaFree(dx));
    puts("PASS");
#endif
    return 0;
}
