/* One client per instantiated deck. Preserve the original linked-list
 * assembly order even when vector lanes follow another permutation. */
#include <unistd.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include "wire.h"
extern double h2now(void);
extern void batch8(const H2Mos*, const double*, double*, double*);
extern void h2scalar(H2Mos, const double*, double*, double*);
static H2Mos *h2m;
static int h2seq,h2exec,h2use,h2mosfallback,h2once;
static int *h2ix,*h2clone,h2nm,h2debug;
static int h2begin[16],h2end[16],h2len[16];
static double h2packus,h2commitus,h2waitus;
static const void* h2origin;
static void h2mos_summary(void){
    fprintf(stderr,"\nDEVICES calls=%d success=%d native_fallback=%d lanes=%d padded=%d models=%d pack_us=%.6f math_us=%.6f commit_us=%.6f\n",
        h2seq,h2exec,h2mosfallback,h2m?h2m->count:0,h2m?h2m->padded:0,h2nm,h2packus,h2waitus,h2commitus);
}
static int h2guard(const double *K){
    int debug=h2debug;
    #include "guard.inc"
    return 1;
}
/*PREAMBLE*/
static int h2init(GENmodel *parent){
    int count=0,m=0,padded=0;
    for(BSIM4v5model *b=(BSIM4v5model*)parent;b;b=BSIM4v5nextModel(b)){
        if(m>=16)return 0;
        h2begin[m]=padded;
        for(BSIM4v5instance *e=BSIM4v5instances(b);e;e=BSIM4v5nextInstance(e)){count++;h2len[m]++;}
        if(!h2len[m]||count>100000)return 0;
        padded+=(h2len[m]+7)&~7;h2end[m]=padded;
        if(h2debug)fprintf(stderr,"model=%d n=%d sign=%d\n",m,h2len[m],b->BSIM4v5type);
        m++;
    }
    if(!count)return 0;
    h2ix=malloc(sizeof(int)*count);
    h2clone=malloc(sizeof(int)*padded);
    if(!h2ix||!h2clone)return 0;
    int at=0;
    h2nm=m;
    for(int u=0;u<m;u++){
        for(int i=h2begin[u];i<h2end[u];i++){
            int valid=i<h2begin[u]+h2len[u];
            if(valid)h2ix[at++]=i;
            h2clone[i]=valid?i:h2begin[u]+h2len[u]-1;
        }
    }
    H2Mos q={0};q.count=count;q.padded=padded;
    if(posix_memalign((void**)&h2m,64,h2bytes(&q)))return 0;
    memset(h2m,0,h2bytes(&q));*h2m=q;
    h2origin=parent;
    /*CONNECT*/
    return 1;
}
static int h2model(GENmodel *parent,CKTcircuit *ckt){
    if(!h2tran)return 0;
    if(!h2once){
        const char *s=getenv("H2_VECTOR");
        h2use=s?atoi(s):0;h2once=1;h2debug=getenv("H2_DEBUG")!=NULL;
        if(atexit(h2mos_summary))exit(129);
#ifdef USE_OMP
        h2use=0;
#endif
    }
    if(!h2use||!(ckt->CKTmode&MODETRAN)||ckt->CKTintegrateMethod!=TRAPEZOIDAL||
       (ckt->CKTmode&(MODEINITSMSIG|MODEDCTRANCURVE|MODETRANOP))||ckt->CKTbypass||
       ckt->CKTorder<1||ckt->CKTorder>2||!ckt->CKTstate0||!ckt->CKTstate1)return 0;
    double t0=h2now();
    int fresh=!h2m;
    if(fresh&&!h2init(parent)){h2use=0;return 0;}
    if(parent!=h2origin)return 0;
/*PACK*/
    for(int m=0;m<h2nm;m++){
        for(int i=h2begin[m]+h2len[m];i<h2end[m];i++){
            int k=h2clone[i];
            if(fresh){
                double *K=fixed+H2BASE(i,H2P);
                for(int j=0;j<H2P;j++)K[j*8]=K[j*8+(k-i)];
            }
            double *D=values+H2BASE(i,H2IN);
            for(int j=0;j<H2IN;j++)D[j*8]=D[j*8+(k-i)];
        }
    }
    memset(stamps,0,(size_t)h->padded*H2OUT*sizeof(double));
    h2seq++;sweepMosCalls+=h->count;
    if(ckt->CKTmode&MODEINITPRED)sweepMosPred+=h->count;
    double t1=h2now();
    if(h2use==1){
        for(int u=0;u<h->count;u++){
            int i=h2ix[u];
            h2scalar(*h,fixed+H2BASE(i,H2P),values+H2BASE(i,H2IN),stamps+H2BASE(i,H2OUT));
        }
    }else if(h2use==2){
        for(int i=0;i<h->padded;i+=H2T)
            batch8(h,fixed+i*H2P,values+i*H2IN,stamps+i*H2OUT);
    }else{
        h->bad=1;/*SUBMIT*/
        if(h->bad){h2mosfallback++;h2use=0;return 0;}
    }
    double t2=h2now();h2packus+=t1-t0;h2waitus+=t2-t1;
/*COMMIT*/
