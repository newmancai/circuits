/* Parallel device-local context creation, process-isolated CUDA runtimes.
 * A single short CPU critical section selects ready requests. No request
 * changes owners between claim and completion. Child exits and joining the
 * trace are inside the wall interval. */
#include <sys/wait.h>
#include <sys/prctl.h>
#include <signal.h>
#include <string>
#include <chrono>
#include <climits>
struct alignas(128) Station {int ready;int domain,bus,device;uint64_t init_ns;char pci[64];};
struct Board {
    alignas(128) int lock,next;
    alignas(128) int end,ready;
    alignas(128) uint64_t size,zero;
    Station station[MB_MAX];
};
static Board *cluster;
static int tracefd=-1;
struct LocalGuard {
    Board *b;
    mutex *m;
    bool held;
    explicit LocalGuard(mutex &p):b(cluster),m(&p){
        if(b){int want=0;held=__atomic_compare_exchange_n(&b->lock,&want,1,0,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED);}
        else held=m->try_lock();
    }
    bool owns_lock()const{return held;}
    ~LocalGuard(){if(held){if(b)__atomic_store_n(&b->lock,0,__ATOMIC_RELEASE);else m->unlock();}}
};
static int attach_table(int fd){
    need(fd>=0,"board");
    cluster=(Board*)mmap(nullptr,sizeof(Board),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    need(cluster!=MAP_FAILED,"board mapping");return fd;
}
static const char* mandatory(const char *name){
    auto s=getenv(name);need(s&&!!*s,name);return s;
}
static void writeout(const vector<Record> &v){
    size_t length=v.size()*sizeof(Record);
    if(!length)return;
    size_t start=__atomic_fetch_add(&cluster->size,(uint64_t)length,__ATOMIC_RELAXED);
    for(size_t at=0;at<length;){
        ssize_t rc=pwrite(tracefd,(const char*)v.data()+at,length-at,start+at);
        if(rc<0&&errno==EINTR)continue;
        need(rc>0,"distributed trace");at+=rc;
    }
}
