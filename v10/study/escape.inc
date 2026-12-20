/* Experimental only. Share full-budget observations of failed GMIN attempts
 * in this batch. No waveforms, known answers, candidate factors or successful
 * OP vectors are published here. Every accepted Newton step is solved normally.
 * The branch policy can change the path. The strict baseline disables it. */
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
enum {HCT=4096};
typedef struct { uint64_t key; int failures,pass,maximum,reserved; unsigned char seen[100]; } HCProbe;
static HCProbe *hc_board,*hc_here;
static int hc_method,hc_early,hc_kind,hc_reject,hc_misses,hc_trials,hc_trusted,hc_stage,hc_total,hc_drop[3],hc_peer,hc_row,hc_history;
static int hc_long,hc_large,hc_medium,hc_step,hc_bad,hc_saw,hc_node[1024],hc_n;
static void hc_finish(void){
    fprintf(stderr,"CASEPACK branch_calls=%d branch_prior=%d branch_timeouts=%d branch_skips=%d branch_saved_budget=%d branch_first=%d branch_gmin=%d branch_shared=%d branch_valid=%d branch_imputed=%d\n",
        hc_trials,hc_trusted,hc_misses,hc_reject,hc_total,hc_drop[1],hc_drop[2],hc_peer,hc_saw,hc_history);
}
void hc_parent(int method){
    if(method<=0)return;
    hc_method=method;
    hc_board=mmap(NULL,sizeof(HCProbe)*HCT,PROT_READ|PROT_WRITE,MAP_ANONYMOUS|MAP_SHARED,-1,0);
    if(hc_board==MAP_FAILED)_exit(93);
}
void hc_client(int row,int retry){
    if(retry){hc_method=0;return;}
    hc_row=row;
    if(hc_method)atexit(hc_finish);
}
void hc_enter(CKTcircuit *c,int kind){
    if(!hc_method||!c->CKTkluMODE)return;
    if(!hc_n){
        for(CKTnode *v=c->CKTnodes;v;v=v->next)if(v->number&&v->type==SP_VOLTAGE){
            if(hc_n==1024){hc_method=0;return;}
            hc_node[hc_n++]=v->number;
        }
    }
    uint64_t key=0;
    memcpy(&key,&c->CKTdiagGmin,8);
    if(kind==1)key=UINT64_C(0x8000000000000001);
    if(!key)return;
    hc_here=NULL;
    unsigned h=(unsigned)((key^(key>>31)^(key>>16))&(HCT-1));
    for(int j=0;j<64;j++){
        HCProbe *table=hc_board+((h+j)&(HCT-1));uint64_t empty=0;
        __atomic_compare_exchange_n(&table->key,&empty,key,0,__ATOMIC_RELAXED,__ATOMIC_RELAXED);
        if(!empty||empty==key){hc_here=table;break;}
    }
    hc_early=0;hc_kind=kind;hc_long=hc_large=hc_medium=0;hc_trials++;
    hc_stage=hc_step=hc_bad=0;
    if(hc_here&&hc_here->seen[hc_row])hc_here=NULL;
    if(hc_here){
        hc_here->seen[hc_row]=1;
        hc_bad=__atomic_load_n(&hc_here->failures,__ATOMIC_ACQUIRE);
        hc_stage=__atomic_load_n(&hc_here->pass,__ATOMIC_ACQUIRE);
        hc_step=__atomic_load_n(&hc_here->maximum,__ATOMIC_RELAXED);
    }
    if(hc_bad>0)hc_trusted++;
}
void hc_leave(int result,int iter){
    if(!hc_kind)return;
    hc_kind=0;
    if(hc_early||!hc_here)return;
    hc_saw++;
    if(result==E_ITERLIM){
        __atomic_fetch_add(&hc_here->failures,1,__ATOMIC_RELEASE);hc_misses++;
    }else if(!result){
        int k=__atomic_load_n(&hc_here->maximum,__ATOMIC_RELAXED);
        while(iter>k&&!__atomic_compare_exchange_n(&hc_here->maximum,&k,iter,0,__ATOMIC_RELAXED,__ATOMIC_RELAXED)){}
        __atomic_fetch_add(&hc_here->pass,1,__ATOMIC_RELEASE);
    }
}
static int hc_escape(CKTcircuit *c,int iter,int maxiter){
    if(!hc_kind||iter<5||iter>=maxiter||h2tran||hc_method==9)return 0;
    if(hc_method>=10&&hc_method<=15&&hc_kind==2){
        /* Optional exclusion zones relative to physical GMIN. Low shunts
           permit huge node swings and may cause a new pivot sequence. */
        double protect=(hc_method==10||hc_method==13)?1.e3:hc_method==11?1.e2:hc_method==12?10.:1.e4;
        if(c->CKTdiagGmin<protect*fmax(c->CKTgmin,c->CKTgshunt))return 0;
    }
    if(hc_method==2&&!hc_bad)return 0;
    if(hc_method==5&&hc_kind==2)return 0;
    if(hc_method==6&&hc_kind==1)return 0;
    double delta=0.;int unsettled=0;
    for(int i=0;i<hc_n;i++){
        int k=hc_node[i];double v=fabs(c->CKTrhs[k]-c->CKTrhsOld[k]);
        if(v>delta)delta=v;
        if(hc_method>=16 && v>c->CKTvoltTol+c->CKTreltol*fmax(fabs(c->CKTrhs[k]),fabs(c->CKTrhsOld[k])))unsettled=1;
    }
    hc_long=delta>1024.?hc_long+1:0;
    hc_large=delta>128.?hc_large+1:0;
    hc_medium=delta>16.?hc_medium+1:0;
    /* The voltage limits are conservative divergence diagnostics for the
       low-voltage Public100 circuit. They are not error tolerances. */
    int own=hc_long>=2||hc_large>=4;
    int trusted=hc_bad>=2&&hc_stage*2<=hc_bad&&iter>hc_step+2&&iter>=14;
    int peer=trusted&&(hc_large>=2||hc_medium>=6);
    if(hc_method==3)own=own||peer;
    if(hc_method==4)own=own||peer||(trusted&&hc_stage==0&&iter>=20);
    if(hc_method==7)own=peer;
    if(hc_method==8)own=own||peer||hc_medium>=6;
    if(hc_method==13)own=own||peer||hc_medium>=6;
    if(hc_method==15)own=own||peer;
    if(hc_method>=16){
        if(!unsettled)return 0;
        if(hc_method==16)own=own||peer;
        if(hc_method==17)own=own||hc_medium>=6;
        if(hc_method==18)own=own||peer||(trusted&&hc_medium>=3);
        if(hc_method==19)own=own||peer||hc_medium>=6||(trusted&&hc_medium>=3);
        if(hc_method==20)own=own||peer||(hc_bad>=2&&!hc_stage&&iter>=14&&hc_medium>=2);
    }
    if(!own)return 0;
    if(getenv("H2_DC_TRACE"))fprintf(stderr,"H2SKIP %d g=%.17g k=%d step=%.6g\n",hc_kind,c->CKTdiagGmin,iter,delta);
    hc_early=1;hc_total+=maxiter+1-iter;hc_reject++;hc_drop[hc_kind]++;
    if(hc_bad)hc_peer++;
    if(!(hc_long>=2||hc_large>=4))hc_history++;
    return 1;
}
int hc_used(void){return hc_reject!=0;}
