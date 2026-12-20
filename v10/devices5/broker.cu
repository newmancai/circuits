// One service thread per GPU, or several CPU vector workers. Only complete
// models are released to ngspice. Group by model and integration stage,
// keep a distinct transient context and parameter set for each slot.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstddef>
#include <cstdint>
#include <cerrno>
#include <algorithm>
#include <vector>
#include <thread>
#include <atomic>
#include <mutex>
#include <ctime>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <linux/futex.h>
#include <unistd.h>
#include <immintrin.h>
#include <cuda_runtime.h>
#include "multibox.h"
#include "step.cuh"
#undef MAX
#undef MIN
using namespace std;
extern "C" void batch8(const H2Mos*,const double*,double*,double*);
static void need(bool ok,const char *s){if(!ok){fprintf(stderr,"FAIL %s %d\n",s,errno);fflush(stderr);_exit(87);}}
#define GPU(expr) do {auto e=(expr);if(e!=cudaSuccess){fprintf(stderr,"CUDA line=%d %s\n",__LINE__,cudaGetErrorString(e));fflush(stderr);_exit(86);}}while(0)
static_assert(sizeof(MBControl)<=MB_OFFSET&&sizeof(H2Mos)<=256);
static_assert(256+MB_OFFSET+MB_PAD*(H2P+H2IN+H2OUT)*sizeof(double)<=MB_BYTES);
struct Plan {
 int used,pad,stage,b[2],cnt[2],sign[2],slot[MB_BATCH],dirty[MB_BATCH];
};
__device__ __forceinline__ double* page(char *base,int slot){return (double*)(base+slot*MB_BYTES+MB_OFFSET);}
__global__ void bring(Plan p,char *input,char *buf){
 int j=blockIdx.x%p.used,l=(blockIdx.x/p.used)*blockDim.x+threadIdx.x,slot=p.slot[j];
 double *in=page(input,slot),*out=page(buf,slot);
 int i=p.dirty[j]?0:p.pad*H2P;
 if(l<32)out[l]=in[l];
 for(int k=i+l;k<p.pad*(H2P+H2IN);k+=blockDim.x*(gridDim.x/p.used))
    out[32+k]=in[32+k];
 for(int k=l;k<p.pad*H2OUT;k+=blockDim.x*(gridDim.x/p.used))
    out[32+p.pad*(H2P+H2IN)+k]=0.;
}
__global__ void group(Plan p,char *buf){
 const int id=blockIdx.x*blockDim.x+threadIdx.x;
 int m=id>=((p.cnt[0]*p.used+31)&~31);
 int task=id-(m?((p.cnt[0]*p.used+31)&~31):0);
 if(task>=p.cnt[m]*p.used)return;
 int j=task/p.cnt[m],i=p.b[m]+task-j*p.cnt[m];
 auto q=page(buf,p.slot[j]);
 double* fixed=q+32,*values=fixed+p.pad*H2P,*stamps=values+p.pad*H2IN;
 evalMos(*(const H2Mos*)q,fixed+H2BASE(i,H2P),values+H2BASE(i,H2IN),stamps+H2BASE(i,H2OUT));
}
__global__ void commit(Plan p,char *buf,char *host){
 int j=blockIdx.x%p.used,l=(blockIdx.x/p.used)*blockDim.x+threadIdx.x,slot=p.slot[j];
 double *src=page(buf,slot)+32+p.pad*H2P,*dst=page(host,slot)+32+p.pad*H2P;
 for(int k=l;k<p.pad*H2KEEP;k+=blockDim.x*(gridDim.x/p.used)){
   int g=k/(H2T*H2KEEP),h=k+g*H2T*(H2IN-H2KEEP);
   dst[h]=src[h];
 }
 for(int k=l;k<p.pad*H2OUT;k+=blockDim.x*(gridDim.x/p.used)){
   int h=k+p.pad*H2IN;dst[h]=src[h];
 }
}
struct Record {
 uint64_t posted,dispatched,finished;
 int slot,seq,token,stage,worker,batch,group,dirty,moved,n;
 float fetch_us,eval_us,return_us,assembly_queue;
};
static_assert(sizeof(Record)==80);
struct Engine{
 int cards=0,clients=0,workers=1,cap=8,hold=0,sticky=0,policy=0;
 int nbytes;
 char *base=nullptr;
 uint64_t start,ctx,loaded;
 atomic<bool> finished{false};atomic<int> ready{0};
 mutex lock;
 int next=0;
 vector<vector<Record>> logs;
 MBControl *ctl(int i){return (MBControl*)(base+MB_BYTES*i);}
 H2Mos *cfg(int i){return (H2Mos*)(base+MB_BYTES*i+MB_OFFSET);}
 bool fits(int i,int owner,uint64_t now){
    MBControl *q=ctl(i);
    if(__atomic_load_n(&q->status,__ATOMIC_ACQUIRE)!=1)return false;
    if(policy==1&&i%workers!=owner)return false;
    if(sticky&&q->last>=0&&q->last!=owner&&now<q->at+(uint64_t)sticky*1000)return false;
    return true;
 }
 int claim(Plan &p,int owner,int *token,int &gid){
    p.used=0;
    unique_lock<mutex> guard(lock,try_to_lock);if(!guard.owns_lock())return 0;
    int earliest=-1;uint64_t at=UINT64_MAX,now=mbclock();
    for(int i=0;i<clients;i++)if(fits(i,owner,now)&&ctl(i)->at<at){earliest=i;at=ctl(i)->at;}
    if(earliest<0)return 0;
    MBControl *u=ctl(earliest);
    p.stage=u->stage;p.pad=cfg(earliest)->padded;
    for(int m=0;m<2;m++){
        p.b[m]=u->begin[m];p.cnt[m]=u->count[m];p.sign[m]=u->type[m];
        need(p.b[m]>=0&&p.cnt[m]>0&&p.b[m]+p.cnt[m]<=p.pad&&p.pad<=MB_PAD,"shape");
    }
    for(int z=0;z<clients&&p.used<cap;z++){
        int i=(z+earliest)%clients;
        if(!fits(i,owner,now))continue;
        auto q=ctl(i);
        if(q->stage!=p.stage||cfg(i)->padded!=p.pad)continue;
        bool good=true;for(int m=0;m<2;m++)good&=p.b[m]==q->begin[m]&&p.cnt[m]==q->count[m]&&p.sign[m]==q->type[m];
        if(!good)continue;
        p.slot[p.used]=i;p.dirty[p.used]=token[i]!=q->token;p.used++;
    }
    if(hold>0&&p.used<cap&&now<at+1000ULL*hold)return 0;
    for(int j=0;j<p.used;j++)__atomic_store_n(&ctl(p.slot[j])->status,3,__ATOMIC_RELEASE);
    gid=next++;
    return p.used;
 }
 void serve(int id){
    char *dbuf=nullptr,*mapped=nullptr;
    cudaStream_t stream=nullptr;cudaEvent_t ev[4]={};
    if(cards){
        GPU(cudaSetDevice(id));
        GPU(cudaHostGetDevicePointer(&mapped,base,0));
        GPU(cudaMalloc(&dbuf,nbytes));
        GPU(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
        for(auto &v:ev)GPU(cudaEventCreate(&v));
    }
    vector<Record> &out=logs[id];out.reserve(100000/workers);
    int tokens[MB_MAX]={};Plan p{};int gid=0;
    uint64_t initialized=mbclock();ready++;
    int idle=0;
    while(!finished.load(memory_order_relaxed)){
        if(!claim(p,id,tokens,gid)){
           if(++idle<128){for(int a=0;a<8;a++)_mm_pause();}
           else if(idle<512)this_thread::yield();
           else {timespec t{0,10000};nanosleep(&t,nullptr);}
           continue;
        }
        uint64_t dispatch=mbclock();idle=0;
        float us[3]={};
        if(cards){
            GPU(cudaEventRecord(ev[0],stream));
            bring<<<p.used*32,128,0,stream>>>(p,mapped,dbuf);
            GPU(cudaEventRecord(ev[1],stream));
            int lanes=((p.cnt[0]*p.used+31)&~31)+((p.cnt[1]*p.used+31)&~31);
            group<<<lanes/32,32,0,stream>>>(p,dbuf);
            GPU(cudaEventRecord(ev[2],stream));
            commit<<<p.used*32,128,0,stream>>>(p,dbuf,mapped);
            GPU(cudaEventRecord(ev[3],stream));
            GPU(cudaGetLastError());GPU(cudaEventSynchronize(ev[3]));
            for(int r=0;r<3;r++)GPU(cudaEventElapsedTime(us+r,ev[r],ev[r+1]));
            for(auto &q:us)q*=1.e3f;
        }else{
            // Single stage group, blocks of one model over all ready worlds.
            // The CPU vector lanes in one block belong to one world.
            for(int m=0;m<2;m++)
             for(int i=p.b[m];i<p.b[m]+p.cnt[m];i+=H2T)
              for(int j=0;j<p.used;j++){
                H2Mos *h=cfg(p.slot[j]);
                double *K=(double*)h+32,*D=K+p.pad*H2P,*R=D+p.pad*H2IN;
                batch8(h,K+i*H2P,D+i*H2IN,R+i*H2OUT);
              }
            us[1]=(mbclock()-dispatch)*.001;
        }
        uint64_t stop=mbclock();
        for(int j=0;j<p.used;j++){
            int i=p.slot[j];auto q=ctl(i);
            out.push_back({q->at,dispatch,stop,i,q->sequence,q->token,q->stage,id,p.used,gid,p.dirty[j],
                    int(q->last>=0&&q->last!=id),cfg(i)->count,us[0],us[1],us[2],0.f});
            tokens[i]=q->token;q->last=id;
            __atomic_store_n(&q->status,2,__ATOMIC_RELEASE);
            syscall(SYS_futex,&q->status,FUTEX_WAKE,1,nullptr,nullptr,0);
        }
    }
    fprintf(stderr,"worker=%d up_ms=%.6f jobs=%zu\n",id,(initialized-start)*1.e-6,out.size());
    if(cards){
        for(auto v:ev)GPU(cudaEventDestroy(v));
        GPU(cudaFree(dbuf));GPU(cudaStreamDestroy(stream));
    }
 }
 void run(char **argv){
    start=mbclock();cards=atoi(argv[3]);clients=atoi(argv[4]);need(clients>=1&&clients<=MB_MAX,"clients");
    auto opt=[](const char *s,int d){return getenv(s)?atoi(getenv(s)):d;};
    workers=cards?cards:opt("H2_STATIONS",8);
    cap=opt("H2_CAP",8);hold=opt("H2_HOLD",0);sticky=opt("H2_AFFINITY",0);
    policy=opt("H2_FIXED",0);need(cap>=1&&cap<=MB_BATCH&&workers>=1&&workers<=MB_MAX,"batch");
    int fd=open(getenv("H2_MAIL"),O_RDWR|O_NOFOLLOW);need(fd>=0,"mail");
    nbytes=clients*MB_BYTES;
    base=(char*)mmap(nullptr,nbytes,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    need(base!=MAP_FAILED,"mmap");close(fd);
    if(cards){
        GPU(cudaSetDevice(0));
        GPU(cudaHostRegister(base,nbytes,cudaHostRegisterMapped|cudaHostRegisterPortable));
    }
    ctx=mbclock();
    vector<thread> group;
    logs.resize(workers);
    for(int i=0;i<workers;i++)group.emplace_back(&Engine::serve,this,i);
    while(ready<workers)this_thread::yield();
    loaded=mbclock();
    fprintf(stderr,"cards=%d workers=%d ctx_ms=%.3f all_ms=%.3f clients=%d cap=%d hold=%d fixed=%d affinity=%d\n",
       cards,workers,(ctx-start)*1.e-6,(loaded-start)*1.e-6,clients,cap,hold,policy,sticky);
    fflush(stderr);getchar();finished=true;
    for(auto &t:group)t.join();
    if(cards)GPU(cudaHostUnregister(base));
    munmap(base,nbytes);
    FILE* f=fopen(argv[5],"wb");need(f,"trace");int calls=0;
    for(auto &rows:logs){need(fwrite(rows.data(),sizeof(Record),rows.size(),f)==rows.size(),"trace write");calls+=int(rows.size());}
    need(!fclose(f),"trace flush");
    fprintf(stderr,"finished calls=%d groups=%d wall_ms=%.4f\n",calls,next,(mbclock()-start)*1.e-6);
 }
};
int main(int argc,char **argv){
    need(argc==8,"arguments");
    Engine engine;engine.run(argv);
}
