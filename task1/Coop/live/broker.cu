// One broker per node, one controlling CPU core per GPU. Each live ngspice
// process owns one host-pinned shared slot. The slot is reusable only after
// the CPU has consumed the answer. No previously solved b or x is available.
#include <cuda_runtime.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <pthread.h>
#include <atomic>
#include <algorithm>
#include <cmath>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <thread>
#include <vector>
#include <string>
#include <immintrin.h>
#include "kernels.cuh"
using namespace std;
static void need(bool ok,const char *s){if(!ok){fprintf(stderr,"error %s\n",s);exit(5);}}
#define OK(x) do{auto err=(x);if(err!=cudaSuccess){fprintf(stderr,"cuda line %d %s %s\n",__LINE__,#x,cudaGetErrorString(err));exit(6);}}while(0)
struct Meta {int n,nz,len,ng;};
struct View {const int *h,*rp,*col,*src,*rails;};
__global__ void independentCheck(View v,double *base,int *fail){
    const int *h=v.h;
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=h[N])return;
    int nz=h[NZ];double *x=base+h[X];
    double res=-base[nz+i],norm=fabs(res);
    for(int k=v.rp[i];k<v.rp[i+1];k++){
        double p=base[v.src[k]]*x[v.col[k]];
        res+=p;norm+=fabs(p);
    }
    if(!isfinite(x[i])||!isfinite(res)||!isfinite(norm)||fabs(res)>1e-10*fmax(norm,1.e-280))atomicExch(fail,1);
    if(i<2*h[NR]&&base[v.rails[i]]!=1.)atomicExch(fail,1);
}
struct Model {
    Meta m{};
    vector<int> desc;
    int *dev=nullptr;
    View v{};
    int h(int k)const{return desc.at(k);}
    void load(const string &file){
        ifstream f(file,ios::binary);
        need(bool(f.read((char*)&m,sizeof(m))),"header");
        need(m.n>0&&m.nz>0&&m.ng<=m.n&&m.len>31,"dimensions");
        size_t num=m.len+2*(m.n+1)+3*m.nz+m.ng;
        desc.resize(num);
        need(bool(f.read((char*)desc.data(),num*4))&&f.peek()==EOF,"layout");
        OK(cudaMalloc(&dev,num*4));OK(cudaMemcpy(dev,desc.data(),num*4,cudaMemcpyHostToDevice));
        int *rp=dev+m.len+m.n+1+m.nz;
        v={dev,rp,rp+m.n+1,rp+m.n+1+m.nz,rp+m.n+1+2*m.nz};
    }
    ~Model(){if(dev)cudaFree(dev);}
};
struct Lane {
    int *ctl=nullptr,*bad=nullptr;
    double *host=nullptr,*d=nullptr;
    size_t bytes=0;
    cudaGraphExec_t graph=nullptr;
    cudaStream_t s=nullptr;
    int jobs=0,failed=0;
    bool busy=false;
    void init(Model &mod,const string &name,int type){
        int n=mod.m.n,nz=mod.m.nz;
        int offset=(33+n+nz+127)/128*64;
        bytes=((size_t(offset)+nz+2*n)*8+4095)/4096*4096;
        int fd=open(name.c_str(),O_RDWR|O_CREAT|O_EXCL,0600);
        need(fd>=0&&ftruncate(fd,bytes)==0,"create slot");
        ctl=(int*)mmap(nullptr,bytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);
        need(ctl!=MAP_FAILED,"map");
        ctl[1]=n;ctl[2]=nz;ctl[3]=offset;
        memcpy(ctl+32,mod.desc.data()+mod.m.len,4ULL*(n+1+nz));
        OK(cudaHostRegister(ctl,bytes,cudaHostRegisterPortable));
        host=(double*)ctl+offset;
        OK(cudaMalloc(&d,8ULL*mod.h(STRIDE)));OK(cudaMalloc(&bad,4));
        OK(cudaStreamCreateWithFlags(&s,cudaStreamNonBlocking));
        OK(cudaStreamBeginCapture(s,cudaStreamCaptureModeThreadLocal));
        OK(cudaMemcpyAsync(d,host,(n+nz)*8,cudaMemcpyHostToDevice,s));
        OK(cudaMemsetAsync(bad,0,4,s));
        if(type==1){
            // Fixed schedule. Every producer completes before the next level.
            for(int r=0;r<2;r++)for(int l=0;l<mod.h(r?NB:NF);l++){
                int start=mod.h(mod.h(r?UP:LP)+l);
                int end=mod.h(mod.h(r?UP:LP)+l+1);
                layer<<<(end-start+127)/128,128,0,s>>>(mod.dev,d,1,r,start,end-start);
            }
        }else{
            local_steps<<<1,type==2?128:256,0,s>>>(mod.dev,d,1);
        }
        finish_rails<<<(mod.h(NR)+127)/128,128,0,s>>>(mod.dev,d,1);
        independentCheck<<<(n+127)/128,128,0,s>>>(mod.v,d,bad);
        OK(cudaMemcpyAsync(host+nz+n,d+mod.h(X),n*8,cudaMemcpyDeviceToHost,s));
        OK(cudaMemcpyAsync(ctl+4,bad,4,cudaMemcpyDeviceToHost,s));
        cudaGraph_t cap;
        OK(cudaStreamEndCapture(s,&cap));OK(cudaGraphInstantiate(&graph,cap,0ULL));OK(cudaGraphDestroy(cap));
        OK(cudaGraphUpload(graph,s));OK(cudaStreamSynchronize(s));
    }
    void submit(){busy=true;OK(cudaGraphLaunch(graph,s));}
    bool finish(bool blocking){
        if(!blocking){
            cudaError_t code=cudaStreamQuery(s);
            if(code==cudaErrorNotReady)return false;OK(code);
        }else OK(cudaStreamSynchronize(s));
        int reject=ctl[4]!=0;
        failed+=reject;jobs++;busy=false;
        __atomic_store_n(ctl,reject?3:2,__ATOMIC_RELEASE);
        return true;
    }
    ~Lane(){
        if(graph)cudaGraphExecDestroy(graph);if(s)cudaStreamDestroy(s);
        if(bad)cudaFree(bad);if(d)cudaFree(d);
        if(ctl){cudaHostUnregister(ctl);munmap(ctl,bytes);}
    }
};
static atomic<bool> quit(false);
static atomic<int> ready(0);
int main(int argc,char **argv){
    need(argc==8,"broker PLAN DIR cards clients engine basecpu depth");
    string file=argv[1],dir=argv[2];
    int cards=atoi(argv[3]),count=atoi(argv[4]),type=atoi(argv[5]),base=atoi(argv[6]),depth=atoi(argv[7]);
    need(cards>0&&cards<=count&&count<=128&&type>=0&&type<=2&&depth>=1,"workers");
    setvbuf(stdout,nullptr,_IOLBF,0);
    vector<thread> workers;
    for(int id=0;id<cards;id++)workers.emplace_back([&,id]{
        cpu_set_t cpus;CPU_ZERO(&cpus);CPU_SET(base+id,&cpus);
        need(!pthread_setaffinity_np(pthread_self(),sizeof(cpus),&cpus),"worker affinity");
        OK(cudaSetDevice(id));OK(cudaFree(nullptr));
        Model mod;mod.load(file);
        vector<Lane> lanes((count+cards-1-id)/cards);
        for(int j=0;j<(int)lanes.size();j++)lanes[j].init(mod,dir+"/"+to_string(j*cards+id),type);
        ready.fetch_add(1);
        long long overlap=0;int idx=0,active=0,peak=0;
        while(!quit.load(memory_order_relaxed)){
            bool moved=false;
            for(auto &q:lanes)if(q.busy&&q.finish(false)){active--;moved=true;}
            int n=lanes.size();
            for(int i=0;i<n&&active<depth;i++){
                auto &q=lanes[idx];idx=(idx+1)%n;
                if(q.busy||__atomic_load_n(q.ctl,__ATOMIC_ACQUIRE)!=1)continue;
                q.submit();overlap+=(active>0);active++;peak=max(peak,active);moved=true;
            }
            if(!moved)_mm_pause();
        }
        int solves=0,bad=0;
        for(auto& q:lanes){need(!q.busy,"incomplete");solves+=q.jobs;bad+=q.failed;}
        printf("worker=%d slots=%zu requests=%d fallback=%d overlap=%lld peak=%d\n",id,lanes.size(),solves,bad,overlap,peak);
    });
    while(ready.load()!=cards)this_thread::sleep_for(chrono::microseconds(100));
    puts("READY");
    (void)getchar();quit.store(true);
    for(auto&t:workers)t.join();
    puts("FINISHED");
}
