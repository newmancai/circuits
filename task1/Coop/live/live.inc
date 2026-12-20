/* Real ngspice transient solves. Only real, identity node-map KLU refactors
 * are eligible. DC, reorder, gmin, unsupported plans and rejected responses
 * use the original factor and original solve without modifying A or b. */
#include <stdint.h>
#include <time.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <immintrin.h>
int h2tran, h2steps, h2accepted, h2rejected, h2badstep;
double h2nitime;
static int h2loads,h2solves,h2reorders,h2gpu,h2fallback,h2skip,h2init,h2saved,h2nr,h2nz;
static double h2loadus,h2facus,h2solveus,h2rpcus;
static const char *h2plan,*h2slot;
static int *h2ctl;
static double *h2io;
static unsigned long long h2ticks;
double h2now(void){
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    return 1e6*(double)ts.tv_sec+1e-3*ts.tv_nsec;
}
static void h2final(void){
    fprintf(stderr,"\nH2STATS steps=%d accepted=%d rejected=%d unconverged=%d loads=%d solves=%d reorders=%d gpu=%d fallback=%d skipped=%d n=%d nz=%d ni_us=%.6f load_us=%.6f factor_us=%.6f solve_us=%.6f rpc_us=%.6f spins=%llu\n",
            h2steps,h2accepted,h2rejected,h2badstep,h2loads,h2solves,h2reorders,h2gpu,h2fallback,h2skip,h2nr,h2nz,h2nitime,h2loadus,h2facus,h2solveus,h2rpcus,h2ticks);
}
static void h2setup(void){
    if(h2init)return;
    h2init=1;h2plan=getenv("H2_PLAN");h2slot=getenv("H2_SLOT");
    if(atexit(h2final))exit(80);
}
static void h2dump(CKTcircuit *c){
    if(!c->CKTkluMODE)return;
    KLUmatrix *s=c->CKTmatrix->SMPkluMatrix;
    if(!s||s->KLUmatrixIsComplex||!s->KLUmatrixNumeric||!s->KLUmatrixSymbolic)return;
    int n=(int)s->KLUmatrixN,nz=s->KLUmatrixAp[n];
    h2nr=n;h2nz=nz;
    if(h2saved||!h2plan)return;
    FILE *f=fopen(h2plan,"wb");
    if(!f)exit(81);
    int dims[]={n,nz};
    fwrite(dims,4,2,f);fwrite(s->KLUmatrixAp,4,n+1,f);fwrite(s->KLUmatrixAi,4,nz,f);
    fwrite(s->KLUmatrixNumeric->Pnum,4,n,f);fwrite(s->KLUmatrixSymbolic->Q,4,n,f);
    fwrite(s->KLUmatrixAx,8,nz,f);fwrite(c->CKTrhs+1,8,n,f);
    if(ferror(f)||fclose(f))exit(82);
    h2saved=1;
}
static int h2try(CKTcircuit *c){
    if(!h2slot)return 0;
    if(!c->CKTkluMODE||c->CKTdiagGmin!=0.){h2skip++;return 0;}
    KLUmatrix *s=c->CKTmatrix->SMPkluMatrix;
    if(!s||s->KLUmatrixIsComplex||!s->KLUmatrixAx){h2skip++;return 0;}
    int n=(int)s->KLUmatrixN,nz=s->KLUmatrixAp[n];
    if(!h2ctl){
        int fd=open(h2slot,O_RDWR|O_NOFOLLOW);
        struct stat statbuf;
        if(fd<0||fstat(fd,&statbuf)||statbuf.st_size<128)exit(83);
        h2ctl=(int*)mmap(NULL,statbuf.st_size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);
        if(h2ctl==MAP_FAILED||h2ctl[0]!=0||h2ctl[1]!=n||h2ctl[2]!=nz||h2ctl[3]*2<33+n+nz||
           ((size_t)h2ctl[3]+nz+2*n)*8>(size_t)statbuf.st_size)exit(84);
        if(memcmp(s->KLUmatrixAp,h2ctl+32,(n+1)*4)||memcmp(s->KLUmatrixAi,h2ctl+33+n,nz*4))exit(85);
        for(int j=1;j<=n;j++)if(s->KLUmatrixNodeCollapsingNewToOld[j]!=(unsigned)j)exit(86);
        h2io=(double*)h2ctl+h2ctl[3];
    }
    if(n!=h2ctl[1]||nz!=h2ctl[2])exit(87);
    memcpy(h2io,s->KLUmatrixAx,(size_t)nz*8);memcpy(h2io+nz,c->CKTrhs+1,(size_t)n*8);
    __atomic_store_n(h2ctl,1,__ATOMIC_RELEASE);
    int state;
    unsigned long long spins=0;
    while((state=__atomic_load_n(h2ctl,__ATOMIC_ACQUIRE))==1){
        _mm_pause();
        if(++spins>500000000ULL)exit(88);
    }
    h2ticks+=spins;
    if(state==2){
        memcpy(c->CKTrhs+1,h2io+nz+n,(size_t)n*8);
        h2gpu++;
    }else if(state==3)h2fallback++;
    else exit(89);
    __atomic_store_n(h2ctl,0,__ATOMIC_RELEASE);
    return state==2;
}
