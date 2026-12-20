/* Collect only predicates for which a transcendental call is issued.
 * Three 16-lane chunks form a 46-device program trace. Do not count the
 * two duplicate lanes. No computed values are stored, including voltages. */
#include <stdint.h>
enum {LSITES=16384};
static uint64_t lmask[LSITES];
static int lwhich[LSITES],lrecords,lbase,lcase;
static FILE* lout;
void mark_active(int key,int active){
    uint64_t bits=(((uint64_t)active&65535)<<lbase)&((1ULL<<46)-1);
    if(!bits)return;
    if(!lout){
        char p[80];snprintf(p,sizeof p,"sites_%d.bin",(int)getpid());
        lout=fopen(p,"wb");if(!lout)_exit(117);
        fprintf(stderr,"CASEPACK schedule_logid=%d\n",(int)getpid());
    }
    if(key<0||key>=LSITES||(lmask[key]&bits))_exit(117);
    if(!lmask[key])lwhich[lrecords++]=key;
    lmask[key]|=bits;
}
static void mark_finish(int dc,int count){
    if(!lout||count!=46||!lrecords)_exit(115);
    int h[2]={dc,lrecords};
    if(fwrite(h,4,2,lout)!=2)_exit(115);
    for(int j=0;j<lrecords;j++){
        int k=lwhich[j];
        uint64_t record=((uint64_t)k<<48)|lmask[k];
        if(fwrite(&record,8,1,lout)!=1)_exit(115);
        lmask[k]=0;
    }
    lrecords=0;
}
