/* Feed a live NGSPICE model evaluation to the existing per-client queue.
 * The page contains numerical scalars and offsets only, no host pointer.
 * A client never sends a second request before the preceding response.
 */
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <fcntl.h>
#include <time.h>
#include <linux/futex.h>
#include <unistd.h>
#include <errno.h>
#include <stdint.h>
#include "wire.h"
extern int h2tran;
extern double h2now(void);
extern int *h2mos_ctl(void);
static H2Mos *h2m;
static int h2seq,h2exec,h2use,h2mosfallback,h2once;
static double h2packus,h2commitus,h2waitus;
static const void* h2origin;
static void h2mos_summary(void){
    fprintf(stderr,"\nH2MODEL calls=%d GPU=%d failures=%d count=%d pack_us=%.6f wait_us=%.6f commit_us=%.6f\n",
        h2seq,h2exec,h2mosfallback,h2m?h2m->count:0,h2packus,h2waitus,h2commitus);
}
static H2Mos *h2newmos(int count){
    const char *place=getenv("H2_SLOT");
    char file[4096];H2Mos q={0};
    if(!place||count<=0||count>100000)return NULL;
    if(snprintf(file,sizeof(file),"%s.transistor",place)>=(int)sizeof(file))exit(122);
    int fd=open(file,O_RDWR|O_NOFOLLOW|O_CREAT|O_TRUNC,S_IRUSR|S_IWUSR);
    if(fd<0)exit(123);
    q.version=1;q.count=count;q.padded=(count+31)&~31;
    size_t size=h2bytes(&q);
    if(ftruncate(fd,size))exit(124);
    H2Mos *p=(H2Mos*)mmap(NULL,size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);
    if(p==MAP_FAILED)exit(125);
    *p=q;
    return p;
}
static int h2_transistors(GENmodel *parent,CKTcircuit *ckt){
    if(!h2tran)return 0;
    if(!h2once){
        const char *s=getenv("H2_MODEL");
        h2use=s&&atoi(s);h2once=1;
        if(atexit(h2mos_summary))exit(129);
#ifdef USE_OMP
        h2use=0;
#endif
    }
    if(!h2use||!(ckt->CKTmode&MODETRAN)||ckt->CKTintegrateMethod!=TRAPEZOIDAL||
       ckt->CKTorder<1||ckt->CKTorder>2||!ckt->CKTstate0||!ckt->CKTstate1)return 0;
    int *ctl=h2mos_ctl();
    if(!ctl||!ctl[7])return 0; /* DC and the first transient order stay on CPU. */
    double t0=h2now();
    int fresh=!h2m;
    if(fresh){
        int n=0;
        for(BSIM4v7model *b=(BSIM4v7model*)parent;b;b=BSIM4v7nextModel(b))
            for(BSIM4v7instance *e=BSIM4v7instances(b);e;e=BSIM4v7nextInstance(e))n++;
        h2m=h2newmos(n);if(!h2m){h2use=0;return 0;}
        h2origin=parent;
    }
    if(parent!=h2origin)return 0;
    H2Mos *h=h2m;
    h->CKTmode=ckt->CKTmode;h->CKTbypass=ckt->CKTbypass;
    h->CKTintegrateMethod=ckt->CKTintegrateMethod;h->CKTorder=ckt->CKTorder;
    h->ag[0]=ckt->CKTag[0];h->ag[1]=ckt->CKTag[1];
    h->prev=ckt->CKTdeltaOld[1];h->vt0=CONSTvt0;h->bad=0;
    h->CKTreltol=ckt->CKTreltol;h->CKTabstol=ckt->CKTabstol;h->CKTvoltTol=ckt->CKTvoltTol;
    h->CKTgmin=ckt->CKTgmin;h->CKTdelta=ckt->CKTdelta;h->CKTtemp=ckt->CKTtemp;
    double *fixed=(double*)h+32,*values=fixed+(size_t)h->padded*H2P;
    double *stamps=values+(size_t)h->padded*H2IN;
    int at=0;
    for(BSIM4v7model *model=(BSIM4v7model*)parent;model;model=BSIM4v7nextModel(model)){
        for(BSIM4v7instance *here=BSIM4v7instances(model);here;here=BSIM4v7nextInstance(here)){
            int i=at++;if(i>=h->count)exit(127);
            struct bsim4SizeDependParam *pParam=here->pParam;
            if(fresh){
                double *K=fixed+H2BASE(i,H2P);
                #include "read-fixed.inc"
            }
            double* D=values+H2BASE(i,H2IN);
            #include "read-values.inc"
            int start=here->BSIM4v7states;
            for(int j=0;j<H2S;j++){
                D[(H2M+j)*H2T]=ckt->CKTstate0[start+j];
                D[(H2M+H2S+j)*H2T]=ckt->CKTstate1[start+j];
                D[(H2M+2*H2S+j)*H2T]=ckt->CKTstate2?ckt->CKTstate2[start+j]:0.;
            }
        }
    }
    if(at!=h->count)exit(128);
    h2seq++;
    double t1=h2now();
    ctl[8]=1;ctl[9]=fresh;ctl[5]=1;
    __atomic_store_n(ctl,1,__ATOMIC_RELEASE);
    __atomic_add_fetch(ctl+6,1,__ATOMIC_RELEASE);
    syscall(SYS_futex,ctl+6,FUTEX_WAKE,1,NULL,NULL,0);
    int state;
    while((state=__atomic_load_n(ctl,__ATOMIC_ACQUIRE))==1){
        struct timespec w={45,0};
        long e=syscall(SYS_futex,ctl,FUTEX_WAIT,1,&w,NULL,0);
        if(e<0&&errno!=EAGAIN&&errno!=EINTR)exit(126);
    }
    ctl[8]=ctl[9]=0;
    __atomic_store_n(ctl,0,__ATOMIC_RELEASE);
    double t2=h2now();h2packus+=t1-t0;h2waitus+=t2-t1;
    if(state!=2||h->bad){h2mosfallback++;return 0;}
    at=0;
    for(BSIM4v7model *model=(BSIM4v7model*)parent;model;model=BSIM4v7nextModel(model)){
        for(BSIM4v7instance *here=BSIM4v7instances(model);here;here=BSIM4v7nextInstance(here)){
            int i=at++,start=here->BSIM4v7states;
            const double *D=values+H2BASE(i,H2IN);
            const double *R=stamps+H2BASE(i,H2OUT);
            #include "commit-values.inc"
            for(int j=0;j<H2S;j++){
                ckt->CKTstate0[start+j]=D[(H2M+j)*H2T];
                ckt->CKTstate1[start+j]=D[(H2M+H2S+j)*H2T];
            }
            ckt->CKTnoncon+=(int)R[H2W*H2T];
            #include "commit-stamps.inc"
        }
    }
    h2exec++;h2commitus+=h2now()-t2;
    return 1;
}
