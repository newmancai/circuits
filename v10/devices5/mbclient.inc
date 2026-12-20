#include "multibox.h"
#include <linux/futex.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <fcntl.h>
#include <errno.h>
#include <unistd.h>
#include <time.h>
static MBControl *mbhold;
static int mbspin;
static int mbconnect(GENmodel *parent){
    if(h2use!=3)return 1;
    const char *file=getenv("H2_MAIL");
    const char *idx=getenv("H2_MAILBOX");
    const char *id=getenv("H2_CASE");
    if(!file||!idx||!id||h2nm!=2||h2m->padded>MB_PAD||h2bytes(h2m)>MB_BYTES-MB_OFFSET)return 0;
    int slot=atoi(idx),token=atoi(id);
    if(slot<0||slot>=MB_MAX||token<=0)return 0;
    int fd=open(file,O_RDWR|O_NOFOLLOW);
    if(fd<0)return 0;
    struct stat st;if(fstat(fd,&st)||st.st_size<(slot+1)*MB_BYTES){close(fd);return 0;}
    char* base=mmap(0,MB_BYTES,PROT_READ|PROT_WRITE,MAP_SHARED,fd,MB_BYTES*slot);
    close(fd);if(base==MAP_FAILED)return 0;
    mbhold=(MBControl*)base;
    if(__atomic_load_n(&mbhold->status,__ATOMIC_ACQUIRE)!=0)exit(95);
    mbhold->token=token;mbhold->slot=slot;mbhold->models=h2nm;mbhold->last=-1;
    int j=0;
    for(BSIM4v5model *b=(BSIM4v5model*)parent;b;b=BSIM4v5nextModel(b)){
        mbhold->type[j]=b->BSIM4v5type;mbhold->count[j]=h2len[j];mbhold->begin[j]=h2begin[j];j++;
    }
    H2Mos *h=(H2Mos*)(base+MB_OFFSET);
    memcpy(h,h2m,h2bytes(h2m));free(h2m);h2m=h;
    mbspin=getenv("H2_MB_SPIN")?atoi(getenv("H2_MB_SPIN")):0;
    return 1;
}
static void mbpublish(H2Mos *h){
    MBControl *c=mbhold;
    if(!c){h->bad=1;return;}
    c->sequence=h2seq;
    c->stage=h->CKTmode|(h->CKTorder<<20);
    c->at=mbclock();
    __atomic_store_n(&c->status,1,__ATOMIC_RELEASE);
    int k=0;
    for(;;){
        int s=__atomic_load_n(&c->status,__ATOMIC_ACQUIRE);
        if(s==2)break;
        if(s!=1&&s!=3)exit(95);
        if(k++<mbspin){__builtin_ia32_pause();continue;}
        struct timespec delta={15,0};
        long e=syscall(SYS_futex,&c->status,FUTEX_WAIT,s,&delta,NULL,0);
        if(e<0&&errno!=EAGAIN&&errno!=EINTR)exit(95);
    }
    __atomic_store_n(&c->status,0,__ATOMIC_RELEASE);
}
