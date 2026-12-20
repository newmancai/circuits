/* Reuse a real KLU numeric factor only if both the structural signature
 * and all current CSC values match. RHS and convergence are entirely local.
 * The parent allocates anonymous pages. One single writer per duplicate set.
 * We never wait for it. The cache lives for just one simulation batch. */
#include <sys/mman.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
enum { FC_MAX=8,FC_WORDS=16384,FC_GENERATIONS=5,FC_SLOTS=768,FC_SIZE=3584 };
typedef struct { int ready,words,sig[FC_WORDS]; } FCLayout;
typedef struct { int ready,gen,count,pad; double vals[FC_SIZE]; } FCFrame;
typedef struct { FCLayout layouts[FC_GENERATIONS];FCFrame frames[FC_SLOTS]; } FCGroup;
typedef struct { double *address; int length; } FCRange;
static FCGroup *fc_groups[FC_MAX],*fc_shared;
static int fc_member[100],fc_leader[100],fc_enabled,fc_sender,fc_generation,fc_attempt,fc_calls;
static int fc_hits,fc_late,fc_diff,fc_published,fc_blocked,fc_ranges,fc_total,fc_struct,fc_checked;
static FCLayout fc_local;
static FCRange fc_range[1024];
static klu_numeric *fc_num;
extern int h2tran;
void hfc_begin(const double *rows,int n,int width,int mode){
    if(!mode||n>100||!n)return;
    int groups=0;fc_enabled=mode;
    for(int i=0;i<n;i++){
        fc_member[i]=-1;
        for(int j=0;j<i;j++)if(mode==2||memcmp(rows+i*width,rows+j*width,width*8)==0){
            if(fc_member[j]<0&&groups<FC_MAX){
                void *p=mmap(NULL,sizeof(FCGroup),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
                if(p==MAP_FAILED)break;
                fc_groups[groups]=p;fc_member[j]=groups++;fc_leader[j]=1;
            }
            fc_member[i]=fc_member[j];break;
        }
    }
}
static void fc_report(void){
    fprintf(stderr,"CASEPACK fc_sender=%d fc_seen=%d fc_written=%d fc_hit=%d fc_miss=%d fc_late=%d fc_unusable=%d fc_values=%d\n",
        fc_sender,fc_calls,fc_published,fc_hits,fc_diff,fc_late,fc_blocked,fc_total);
}
void hfc_client(int row,int retry){
    if(!fc_enabled||retry||fc_member[row]<0)return;
    fc_shared=fc_groups[fc_member[row]];fc_sender=fc_leader[row];atexit(fc_report);
}
static void fc_reorder(void){
    if(!fc_shared||!h2tran)return;
    fc_generation++;fc_struct=fc_checked=0;fc_num=NULL;
}
static int fc_words(const int *v,int n){
    if(n<=0)return n==0;
    if(n>FC_WORDS-fc_local.words||!v)return 0;
    memcpy(fc_local.sig+fc_local.words,v,4*(size_t)n);fc_local.words+=n;
    return 1;
}
static int fc_push(double *p,int n){
    if(!n)return 1;
    if(!p||n<0||fc_ranges==1024||n>FC_SIZE-fc_total)return 0;
    fc_range[fc_ranges++]=(FCRange){p,n};fc_total+=n;return 1;
}
static int fc_plan(KLUmatrix *a){
    klu_numeric *N=a->KLUmatrixNumeric;
    klu_symbolic *S=a->KLUmatrixSymbolic;
    if(!S||!N||a->KLUmatrixIsComplex||!N->Rs||S->n!=N->n||N->n>512||N->n<1)return 0;
    int n=N->n,nz=a->KLUmatrixAp[n];
    int head[]={n,nz,N->nblocks,N->nzoff,a->KLUmatrixCommon->scale};
    if(head[4]!=2||nz<0||nz>FC_SIZE||N->nblocks!=S->nblocks||N->nzoff<0)return 0;
    fc_local.words=0;fc_ranges=0;fc_total=nz;
    if(!fc_words(head,5)||!fc_words(a->KLUmatrixAp,n+1)||!fc_words(a->KLUmatrixAi,nz)||
       !fc_words(S->Q,n)||!fc_words(S->R,N->nblocks+1)||!fc_words(N->Pnum,n)||!fc_words(N->Pinv,n)||
       !fc_words(N->Offp,n+1)||!fc_words(N->Offi,N->nzoff))return 0;
    if(!fc_push(N->Udiag,n)||!fc_push(N->Rs,n)||!fc_push(N->Offx,N->nzoff))return 0;
    for(int b=0;b<N->nblocks;b++){
        if(S->R[b+1]-S->R[b]<=1)continue;
        double *block=N->LUbx[b];if(!block)return 0;
        for(int col=S->R[b];col<S->R[b+1];col++)for(int u=0;u<2;u++){
            int first=(u?N->Uip:N->Lip)[col],len=(u?N->Ulen:N->Llen)[col];
            if(!fc_words(&len,1)||len<0||len>n)return 0;
            if(!len)continue;
            int indexwords=(len+1)/2;
            if(first<0||(size_t)first+indexwords+len>N->LUsize[b])return 0;
            if(!fc_words((int*)(block+first),len)||!fc_push(block+first+indexwords,len))return 0;
        }
    }
    fc_num=N;fc_struct=1;
    if(fc_sender){
        FCLayout *out=fc_shared->layouts+fc_generation;
        out->words=fc_local.words;memcpy(out->sig,fc_local.sig,4*(size_t)out->words);
        __atomic_store_n(&out->ready,1,__ATOMIC_RELEASE);
    }
    return 1;
}
static FCFrame *fc_next;
static int fc_reuse(KLUmatrix *a){
    fc_next=NULL;
    if(!h2tran||!fc_shared)return 0;
    int id=fc_calls++;
    if(id>=FC_SLOTS||fc_generation>=FC_GENERATIONS||!a||!a->KLUmatrixCommon||
       a->KLUmatrixCommon->status!=KLU_OK||(!fc_struct&&!fc_plan(a))||fc_num!=a->KLUmatrixNumeric){
        fc_blocked++;return 0;
    }
    FCFrame *h=fc_shared->frames+id;
    if(fc_sender){fc_next=h;return 0;}
    if(!__atomic_load_n(&h->ready,__ATOMIC_ACQUIRE)){fc_late++;return 0;}
    if(h->gen!=fc_generation||h->count!=fc_total){fc_diff++;return 0;}
    if(!fc_checked){
        FCLayout *s=fc_shared->layouts+fc_generation;
        if(!__atomic_load_n(&s->ready,__ATOMIC_ACQUIRE)||s->words!=fc_local.words||
           memcmp(s->sig,fc_local.sig,4*(size_t)s->words)){fc_diff++;return 0;}
        fc_checked=1;
    }
    int nz=a->KLUmatrixAp[fc_num->n];
    if(memcmp(a->KLUmatrixAx,h->vals,8*(size_t)nz)){fc_diff++;return 0;}
    int off=nz;
    for(int k=0;k<fc_ranges;k++){
        FCRange r=fc_range[k];memcpy(r.address,h->vals+off,8*(size_t)r.length);off+=r.length;
    }
    fc_hits++;
    a->KLUmatrixCommon->numerical_rank=-1;a->KLUmatrixCommon->singular_col=-1;
    return 1;
}
static void fc_record(KLUmatrix *a,int ok){
    FCFrame *f=fc_next;fc_next=NULL;
    if(!f||!ok||a->KLUmatrixCommon->status!=KLU_OK)return;
    f->gen=fc_generation;f->count=fc_total;
    int off=a->KLUmatrixAp[fc_num->n];
    memcpy(f->vals,a->KLUmatrixAx,8*(size_t)off);
    for(int k=0;k<fc_ranges;k++){
        FCRange r=fc_range[k];memcpy(f->vals+off,r.address,8*(size_t)r.length);off+=r.length;
    }
    __atomic_store_n(&f->ready,1,__ATOMIC_RELEASE);fc_published++;
}
