#include "collect.cuh"
#include "channel.h"
#include <cuda/atomic>
#include <atomic>
#include <thread>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <signal.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <linux/futex.h>
using Flag=cuda::atomic_ref<int,cuda::thread_scope_system>;
template<class T> static __device__ __forceinline__ void nx_copy(T *to,const T *from){
    static_assert(sizeof(T)%8==0);
    auto a=(unsigned long long*)to;auto b=(const unsigned long long*)from;
    for(int i=threadIdx.x;i<(int)(sizeof(T)/8);i+=NX_THREADS)a[i]=b[i];
}
#if NX_TUNE & 1024
/* Payload compression by identity only. A and B are byte-for-byte identical
   outside the supplied fields. A warp may leave an unchanged 256-byte
   region of the mapped host vector in place. No floating-point tolerance. */
static __device__ __forceinline__ void nx_outer(NsState *out,const NsState *in){
    constexpr int words=sizeof(NsState)/8;
    constexpr int at=offsetof(NsState,D)/8,end=at+NP*H2IN;
    static_assert(offsetof(NsState,D)%8==0&&sizeof(NsState)%8==0);
    auto y=(unsigned long long*)out;
    auto x=(const unsigned long long*)in;
    for(int i=threadIdx.x;i<at;i+=NX_THREADS)y[i]=x[i];
    for(int i=threadIdx.x+end;i<words;i+=NX_THREADS)y[i]=x[i];
}
static __device__ __forceinline__ void nx_patch_load(NsState *out,const NsState *in,NxWork *w,int mode,const uint32_t *mask){
    nx_outer(out,in);
    auto a=(unsigned long long*)out->D;
    auto b=(const unsigned long long*)in->D;
    auto e=(unsigned long long*)w->echo;
    if(mode&4){
        /* Read all prior states before replacing any of them. Advancing
           a time point usually shifts history by one, whereas a retry
           often leaves it unchanged. Each reuse is authorized by an
           exact host-side comparison against the last committed echo. */
        for(int i=threadIdx.x;i<NP*H2IN;i+=NX_THREADS){
            int f=i/H2T%H2IN-H2M, tile=i/(H2T*H2IN);
            if(f<0)e[i]=a[i];
            else{
                int m=tile*8+(f>>5);
                uint32_t bit=1u<<(f&31);
                bool same=(mask[m]&bit)!=0;
                bool shift=f>=H2S&&f<3*H2S&&(mask[m+4]&bit)!=0;
                e[i]=same?a[i]:(shift?a[i-H2T*H2S]:b[i]);
            }
        }
        __syncthreads();
        for(int i=threadIdx.x;i<NP*H2IN;i+=NX_THREADS)a[i]=e[i];
        return;
    }
    for(int i=threadIdx.x;i<NP*H2IN;i+=NX_THREADS){
        bool keep=(mode&1)&&(i%(H2IN*H2T))<H2M*H2T;
        unsigned long long v;
        if(keep)v=a[i];else{v=b[i];a[i]=v;}
        if(mode&2)e[i]=v;
    }
}
static __device__ __forceinline__ int nx_patch_store(NsState *out,const NsState *in,const NxWork *w){
    nx_outer(out,in);
    auto a=(unsigned long long*)out->D;
    auto b=(const unsigned long long*)in->D;
    auto e=(const unsigned long long*)w->echo;
    static_assert((NP*H2IN)%32==0);
    int saved=0;
    for(int i=threadIdx.x;i<NP*H2IN;i+=NX_THREADS){
        unsigned long long v=b[i];
        if(__any_sync(0xffffffff,v!=e[i]))a[i]=v;
        else saved+=256;
    }
    return saved;
}
#endif
template<int Q> __global__ __launch_bounds__(NX_THREADS)
void nx_worker(NxChannel *chan,NsLayout *deck,NsState *jobs,NxWork *work,int card,int ng,int poll,int count){
    const int base=blockIdx.x;
    const int t=threadIdx.x;
    __shared__ int ticket,install,selected,patch,saved;
    __shared__ uint32_t masks[NP/H2T*8];
    __shared__ int done[Q],keys[Q];
    int cursor=0;
    if(t==0)for(int i=0;i<Q;i++){
        const int idx=base+i*gridDim.x;
        if(idx>=count)break;
        done[i]=0;keys[i]=-1;
        Flag(chan->slot[idx*ng+card].done).store(-1,cuda::memory_order_release);
    }
    while(true){
        if(t==0){
            for(;;){
                int loc=cursor;
                int idx=base+loc*gridDim.x;
                if(Q>1)cursor=(cursor+1<Q&&idx+(int)gridDim.x<count)?cursor+1:0;
                NxSlot *a=chan->slot+idx*ng+card;
                int n=Flag(a->ask).load(cuda::memory_order_acquire);
                if(n!=done[loc]){
                    ticket=done[loc]=n;
                    selected=idx;
                    install=n>0&&a->key!=keys[loc];
#if NX_TUNE & 1024
                    patch=a->prefer& (install?2:7);
                    saved=0;
#endif
                    if(install)keys[loc]=a->key;
                    break;
                }
                if(Q>1&&cursor)continue;
                if(poll)__nanosleep(poll);
            }
        }
        __syncthreads();
        if(ticket<0)return;
        const int idx=selected;
        NxSlot *slot=chan->slot+idx*ng+card;
        NsLayout *l=deck+idx;NsState *s=jobs+idx;NxWork *w=work+idx;
        const unsigned long long start=clock64();
        if(install)nx_copy(l,&slot->device);
#if NX_TUNE & 1024
        if(patch&4){
            if(t<NP/H2T*8)masks[t]=slot->mask[t/8][(t/4)%2][t%4];
            __syncthreads();
        }
        if(patch)nx_patch_load(s,&slot->data,w,patch,masks);else
#endif
        nx_copy(s,&slot->data);
        __syncthreads();
        nx_run<false,true>(l,s,w,nullptr);
        __syncthreads();
        if(!w->rc&&w->rounds>0&&w->rounds<=s->limit){
#if NX_TUNE & 1024
            if(patch&2){
                int fewer=nx_patch_store(&slot->data,s,w);
                if(!(t&31))atomicAdd(&saved,fewer);
            }else
#endif
            nx_copy(&slot->data,s);
#if NX_TUNE & 128
            if(s->flags&NS_FINAL)nx_copy(&slot->proof,&w->proof);
#endif
        }
        __syncthreads();
        if(t==0){
            slot->status=w->rc;slot->completed=w->rc?0:w->rounds;
            slot->cache=!install;slot->executed=w->rounds+(w->rc!=0);
#if NX_TUNE & 1024
            slot->saved=saved;
#endif
#if NX_TUNE & 128
            slot->executed+=w->stopped;
#endif
            for(int j=0;j<4;j++)slot->cycles[j]=w->t[j];
            slot->cycles[4]=clock64()-start;
            Flag(slot->done).store(ticket,cuda::memory_order_release);
        }
        __syncthreads();
    }
}
template<int Q> static void launch_workers(NxChannel *mapped,int card,int ng,int n,int poll,int sm,NsLayout *l,NsState *s,NxWork *w){
    int cap;
    CU(cudaFuncSetAttribute(nx_worker<Q>,cudaFuncAttributeMaxDynamicSharedMemorySize,sizeof(NxTemp)));
    CU(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&cap,nx_worker<Q>,NX_THREADS,sizeof(NxTemp)));
    int active=std::min(n,sm*cap);
    if(active*Q<n){fprintf(stderr,"not enough independent persistent blocks\n");exit(104);}
    nx_worker<Q><<<active,NX_THREADS,sizeof(NxTemp)>>>(mapped,l,s,w,card,ng,poll,n);
    CU(cudaGetLastError());
}
static void setup(int card,int ng,NxChannel *chan,int poll,std::atomic<int> &started,std::atomic<int> &stop){
    CU(cudaSetDevice(card));
    cudaDeviceProp prop;CU(cudaGetDeviceProperties(&prop,card));
    if(!prop.canMapHostMemory||prop.major<9){fprintf(stderr,"incompatible GPU %d\n",card);exit(104);}
    char addr[64];
    CU(cudaDeviceGetPCIBusId(addr,sizeof addr,card));
    std::string id(addr);
    std::transform(id.begin(),id.end(),id.begin(),[](unsigned char c){return std::tolower(c);});
    chan->gpu[card].numa=-1;
    std::ifstream numa("/sys/bus/pci/devices/"+id+"/numa_node");
    if(numa)numa>>chan->gpu[card].numa;
    const int n=(chan->nslots+ng-1-card)/ng;
    NxChannel *mapped;
    CU(cudaHostGetDevicePointer(&mapped,chan,0));
    NsLayout *l=allocate<NsLayout>(n);NsState *s=allocate<NsState>(n);NxWork *w=allocate<NxWork>(n);
    if(n<=prop.multiProcessorCount)launch_workers<1>(mapped,card,ng,n,poll,prop.multiProcessorCount,l,s,w);
    else launch_workers<4>(mapped,card,ng,n,poll,prop.multiProcessorCount,l,s,w);
    for(int i=card;i<chan->nslots;i+=ng){
        while(__atomic_load_n(&chan->slot[i].done,__ATOMIC_ACQUIRE)!=-1){
            auto e=cudaStreamQuery(nullptr);if(e!=cudaErrorNotReady)CU(e);
            std::this_thread::sleep_for(std::chrono::microseconds(100));
        }
    }
    started++;
    while(!stop.load())std::this_thread::sleep_for(std::chrono::microseconds(150));
    CU(cudaDeviceSynchronize());CU(cudaFree(w));CU(cudaFree(s));CU(cudaFree(l));
}
/* Optional notification layer. The device is the sole writer of done.
   A supervisor wakes a sleeping owner only after the matching completion.
   A delayed or lost wake cannot replace the acquire check in the client. */
static void relay(int id,int stride,NxChannel *ch,int count,std::atomic<int>&stop){
    uint64_t scans=0,notify=0,hit=0;
    while(!stop.load(std::memory_order_relaxed)){
        int pending=0;
        for(int i=id;i<count;i+=stride){
            NxSlot *s=ch->slot+i;
            int q=__atomic_load_n(&s->requested,__ATOMIC_ACQUIRE);
            if(!q)continue;
            pending++;
            if(__atomic_load_n(&s->done,__ATOMIC_ACQUIRE)!=q)continue;
            if(!__atomic_compare_exchange_n(&s->requested,&q,0,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED))continue;
            int n=syscall(SYS_futex,&s->done,FUTEX_WAKE,1,nullptr,nullptr,0);
            if(n<0){perror("FUTEX_WAKE");abort();}
            notify++;hit+=n;
        }
        scans++;
        if(!pending)std::this_thread::sleep_for(std::chrono::microseconds(60));
        else __asm__ __volatile__("pause");
    }
    fprintf(stderr,"RELAY thread=%d scans=%llu ready=%llu hit=%llu\n",id,(unsigned long long)scans,
            (unsigned long long)notify,(unsigned long long)hit);
}
int main(int argc,char**argv){
    if(argc!=5)return 1;
    pid_t parent=getppid();if(prctl(PR_SET_PDEATHSIG,SIGTERM)||getppid()!=parent)return 2;
    const int ng=atoi(argv[2]),n=atoi(argv[3]),poll=atoi(argv[4]);
    int visible;CU(cudaGetDeviceCount(&visible));
    if(ng>visible||ng<1||ng>8||n<ng||n>NX_MAX_JOBS||poll<0||poll>100000)return 3;
    size_t len=(sizeof(NxChannel)+4095)/4096*4096;
    int fd=open(argv[1],O_RDWR|O_NOFOLLOW);
    struct stat st;
    if(fd<0||fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=getuid()||
       (st.st_mode&077)||st.st_size!=0||ftruncate(fd,len))return 4;
    auto *ch=(NxChannel*)mmap(nullptr,len,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);
    if(ch==MAP_FAILED)return 5;
    memset(ch,0,len);ch->nslots=n;ch->cards=ng;
    const char *nrelay=getenv("NX_RELAYS");
    int supervisors=nrelay?atoi(nrelay):0;
    if(supervisors<0||supervisors>4)return 7;
    ch->capabilities=((NX_TUNE&1024)?3:0)|(supervisors?4:0);
    for(int i=0;i<n;i++)ch->slot[i].card=i%ng;
    CU(cudaSetDevice(0));CU(cudaHostRegister(ch,len,cudaHostRegisterPortable|cudaHostRegisterMapped));
    std::atomic<int> started{0},stop{0};
    vector<std::thread> workers;
    for(int i=0;i<ng;i++)workers.emplace_back(setup,i,ng,ch,poll,std::ref(started),std::ref(stop));
    while(started<ng)std::this_thread::sleep_for(std::chrono::microseconds(100));
    for(int i=0;i<supervisors;i++)workers.emplace_back(relay,i,supervisors,ch,n,std::ref(stop));
    __atomic_store_n(&ch->magic,NX_CHANNEL_MAGIC,__ATOMIC_RELEASE);
    printf("READY cards=%d slots=%d bytes=%zu shared=%zu build=%d\n",ng,n,len,sizeof(NxTemp),NX_TUNE);fflush(stdout);
    char c;while(read(0,&c,1)<0&&errno==EINTR){}
    for(int i=0;i<n;i++)__atomic_store_n(&ch->slot[i].ask,-2,__ATOMIC_RELEASE);
    stop=1;
    for(auto &w:workers)w.join();
    for(int j=0;j<ng;j++){
        auto &g=ch->gpu[j];
        printf("CARD id=%d numa=%d active=%d submitted=%d committed=%d rejected=%d client_ns=%llu bytes=%llu\n",j,g.numa,g.active,g.launched,g.rounds,g.rejected,(unsigned long long)g.wait,(unsigned long long)g.transfers);
    }
    CU(cudaHostUnregister(ch));munmap(ch,len);fflush(stdout);
    return 0;
}
