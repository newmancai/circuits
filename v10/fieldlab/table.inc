/* This table dies with the very last client of one batch. The key is the
 * entire checked immutable model instance in this generation. Hash equality
 * alone never admits a hit. Writers publish with release semantics. */
#include <sys/mman.h>
#include <stdint.h>
enum {RFIX=1024,FORMULAS=__COUNT__};
typedef struct{int state;uint64_t tag;double fixed[H2P],work[FORMULAS];} FSlot;
static FSlot *ftable;
static int fmiss,fhit,fbusy,famount,fseen;
static void fdone(void){
    fprintf(stderr,"CASEPACK share_models=%d share_fhit=%d share_fmiss=%d share_fbusy=%d\n",famount,fhit,fmiss,fbusy);
}
static void __attribute__((constructor)) fparent(void){
    if(!getenv("H2_SHARE_FIXED")||!atoi(getenv("H2_SHARE_FIXED"))||!getenv("H2_BIND_IN"))return;
    void *p=mmap(NULL,sizeof(FSlot)*RFIX,PROT_READ|PROT_WRITE,MAP_ANONYMOUS|MAP_SHARED,-1,0);
    if(p!=MAP_FAILED)ftable=(FSlot*)p;
}
static __attribute__((optimize("O3,fp-contract=off"))) void fprepare(double *K){
    if(!fseen){fseen=1;atexit(fdone);}
    famount++;
    double pack[H2P],vals[FORMULAS];
    FSlot *save=NULL;
    uint64_t hash=0;
    if(ftable){
        hash=UINT64_C(0x46b671df4e66ba69);
        for(int k=0;k<H2P;k++){
            uint64_t x;
            pack[k]=K[k*H2T];
            memcpy(&x,pack+k,8);
            hash=(hash^x)*UINT64_C(1099511628211);
        }
        hash^=hash>>37;hash^=hash>>16;
        for(int j=0;j<32;j++){
            FSlot *p=ftable+((hash+j)&(RFIX-1));
            int q=__atomic_load_n(&p->state,__ATOMIC_ACQUIRE);
            if(q==2){
                if(p->tag!=hash||memcmp(pack,p->fixed,sizeof pack))continue;
                memcpy(vals,p->work,sizeof vals);fhit++;goto assign;
            }
            if(q==1){fbusy++;break;}
            int fresh=0;
            if(!__atomic_compare_exchange_n(&p->state,&fresh,1,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)){
                fbusy++;break;
            }
            save=p;
            break;
        }
    }
    fmiss++;
    __CALCULATE__
    if(save){
        save->tag=hash;
        memcpy(save->fixed,pack,sizeof pack);
        memcpy(save->work,vals,sizeof vals);
        __atomic_store_n(&save->state,2,__ATOMIC_RELEASE);
    }
assign:
    __WRITE__
}
