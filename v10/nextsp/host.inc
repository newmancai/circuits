/* Included from mos5.inc inside the instrumented ngspice-47 build only. */
#include "wire2.h"
#include "ngspice/smpdefs.h"
#include "../cap/capdefs.h"
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <stdatomic.h>
#include <time.h>
extern int ns_ix,ns_retry,ns_policy,ns_trace,ns_seq,ns_kind,ns_gpu,ns_capture,ns_begin_at,ns_rounds;
extern int ns_direct,ns_tr;
static int nx_start_tr,nx_span,nx_tgate,nx_tried_tr,nx_ineligible_tr;
static int nx_initialized_tr,nx_dcpass;
static int nx_wants_tr=1,nx_min_load;
static int nx_route_step(void);
static int nx_can_pred,nx_staged,nx_was_pred,nx_predcount,nx_predok,nx_predretry;
static int nx_stage_predictor(CKTcircuit*,const H2Mos*,const double*);
int nx_final;
int nx_final_checks,nx_final_rejects;
static NsTransient nx_t;
static int nx_cap_index[3];
static uint64_t nx_task_ns(void){
    struct timespec t;clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t);
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static uint64_t nx_anchorclock;
static int nx_admitted_mode(CKTcircuit *c){
    if(h2tran)return ns_tr&&c->CKTmode==257&&c->CKTintegrateMethod==TRAPEZOIDAL&&
         (c->CKTorder==1||c->CKTorder==2)&&c->CKTstate1&&c->CKTdiagGmin==0.;
    return (c->CKTmode==288&&ns_kind==2)||(ns_direct&&ns_kind==1&&c->CKTmode==1056&&!c->CKThadNodeset);
}
extern int nx_exact_layout(KLUmatrix *);
static NsLayout nx_layout;
static int nx_state[NP],nx_ready,nx_attempt,nx_active,nx_pos,nx_eligible,nx_unavailable;
static NsState nx_in;
static NsCheck nx_proof;
static FILE *nx_dump;
static double nx_src;
static int nx_gate,nx_noncon,nx_filters,nx_veto;
static double *nx_fixed(void){return (double*)h2m+32;}
static double *nx_d(void){return nx_fixed()+NP*H2P;}
static double *nx_r(void){return nx_d()+NP*H2IN;}
static void nx_write(const void *ptr,size_t n){
    if(!nx_dump||fwrite(ptr,n,1,nx_dump)!=1)_exit(106);
}
static void nx_tag(int a){nx_write(&a,sizeof(a));}
static int nx_target(double *p,KLUmatrix *a){
    uintptr_t addr=(uintptr_t)p,base=(uintptr_t)a->KLUmatrixAx;
    if(addr>=base && addr<base+NZ*sizeof(double) && !(addr&7))return (int)((addr-base)/8);
    return -1;
}
/* Only allow constant source/resistor contributions and DC open capacitors
   of the already schema-checked circuit. One additional linear-only load
   is overwritten by the original complete CKTload immediately afterwards. */
static int nx_init(CKTcircuit *c){
    nx_gate=getenv("NS_GATE")?atoi(getenv("NS_GATE")):0;
    nx_dcpass=getenv("NS_PASS")?atoi(getenv("NS_PASS")):0;
    if(ns_tr){
        nx_start_tr=getenv("NS_START")?atoi(getenv("NS_START")):1;
        nx_span=getenv("NS_SPAN")?atoi(getenv("NS_SPAN")):6;
        nx_tgate=getenv("NS_TGATE")?atoi(getenv("NS_TGATE")):0;
        if(nx_start_tr<1||nx_start_tr>12||nx_span<1||nx_span>32)_exit(109);
    }
    if(h2tran||ns_retry||!h2m||h2m->count!=NM||h2m->padded!=NP||
        h2origin==NULL||!hh_shadow||!hh_strict||h2use!=2||!h2dc||!c->CKTkluMODE||
        c->CKTnodeDamping||c->CKTbypass)return -1;
    KLUmatrix *a=c->CKTmatrix->SMPkluMatrix;
    if(!a||a->KLUmatrixN!=NN||a->KLUmatrixIsComplex||a->KLUmatrixAp[NN]!=NZ)return -2;
    NsLayout *l=&nx_layout;
    int found=-1;
    for(int i=0;i<DEVmaxnum;i++)if(c->CKThead[i]==h2origin)found=i;
    if(found<0)return -3;
    for(CKTnode *v=c->CKTnodes;v;v=v->next){
        if(v->number<0||v->number>NN||v->icGiven)return -4;
        if(v->number)l->type[v->number-1]=(v->type==SP_VOLTAGE);
    }
    for(int i=0;i<NN;i++){
        if(a->KLUmatrixNodeCollapsingNewToOld[i+1]!=i+1)return -5;
        if(a->KLUloadDiagGmin && a->KLUmatrixDiag[i]){
            int pos=nx_target(a->KLUmatrixDiag[i],a);
            if(pos<0)return -6;
            l->gmin[pos]=1;
        }
    }
    int at=0,dst[NM][NC],idx[NM];
    for(BSIM4v5model *m=(BSIM4v5model*)h2origin;m;m=BSIM4v5nextModel(m)){
        for(BSIM4v5instance *here=BSIM4v5instances(m);here;here=BSIM4v5nextInstance(here)){
            if(at>=NM)return -7;
            int i=idx[at]=h2ix[at];
            if(i!=at)return -8;
            nx_state[i]=here->BSIM4v5states;
            /*MAP*/
            for(int j=0;j<NV;j++)if(l->node[i][j]>NN)return -9;
            for(int j=0;j<NC;j++){
                int p=dst[at][j];
                if(p>=NR)return -10;
                if(p>=0)l->offset[p+1]++;
            }
            at++;
        }
    }
    if(at!=NM)return -11;
    for(int i=NM;i<NP;i++)memcpy(l->node[i],l->node[h2clone[i]],NV);
    for(int k=0;k<NR;k++)l->offset[k+1]+=l->offset[k];
    int used[NR]={0};
    for(int k=0;k<NM;k++)for(int j=0;j<NC;j++){
        int p=dst[k][j];
        if(p>=0)l->entry[l->offset[p]+used[p]++]=H2BASE(idx[k],H2OUT)+ns_rd(j)*H2T;
    }
    c->CKThead[found]=NULL;
    int error=CKTload(c);
    c->CKThead[found]=h2origin;
    c->CKTnoncon=0;
    if(error)return -12;
    memcpy(l->linear,a->KLUmatrixAx,NZ*sizeof(double));
    memcpy(l->linear+NZ,c->CKTrhs+1,NN*sizeof(double));
    nx_src=c->CKTsrcFact;
    memcpy(l->K,nx_fixed(),sizeof(l->K));l->idx=ns_ix;
    if(ns_capture){
        char path[1024];const char *prefix=getenv("NS_DIR");
        if(!prefix||snprintf(path,sizeof(path),"%s/case%03d.bin",prefix,ns_ix)>=(int)sizeof(path))_exit(106);
        nx_dump=fopen(path,"wbx");if(!nx_dump)_exit(106);
        nx_tag(NS_MAGIC);nx_write(l,sizeof(*l));
    }
    return 1;
}
void nx_pre(CKTcircuit *c,int it){
    if(ns_gpu>=3&&!it)nx_anchorclock=nx_task_ns();
    if(h2tran){
        if(!it)ns_seq++;
        nx_staged=nx_was_pred=0;
        if(!it&&nx_min_load)nx_wants_tr=nx_route_step();
        if(!nx_wants_tr){nx_can_pred=0;return;}
        nx_can_pred=ns_tr>=4&&ns_gpu&&!it&&nx_ready==1&&c->CKTmode==0x2001&&
            !(c->CKTniState&NISHOULDREORDER)&&c->CKTdiagGmin==0.&&c->CKTsrcFact==1.&&
            !c->CKTnodeDamping&&!c->CKTbypass&&c->CKTstate1&&c->CKTstate2&&
            c->CKTintegrateMethod==TRAPEZOIDAL&&(c->CKTorder==1||c->CKTorder==2)&&
            c->CKTkluMODE&&nx_span>=2&&nx_exact_layout(c->CKTmatrix->SMPkluMatrix);
        return;
    }
    if(ns_retry||nx_ready!=0)return;
    if(!ns_kind){
        /* A successful DC predictor can leave only two Newton steps.
           Build the target's own static load after the first complete
           assembly, just before the next one overwrites the linear probe.
           DC stays on the CPU in seeded targets. */
        extern int nb_target_active(void);
        if(!ns_tr||!ns_gpu||it<1||c->CKTmode!=288||c->CKTdiagGmin!=0.||
           !nb_target_active())return;
    }else if(!nx_admitted_mode(c)||it<3)return;
    nx_ready=nx_init(c);
    if(nx_ready<0)fprintf(stderr,"NXLOAD rc=%d strict=%d shadow=%d enable=%d damp=%d bypass=%d\n",
         nx_ready,hh_strict,hh_shadow,h2dc,c->CKTnodeDamping,c->CKTbypass);
}
void nx_after_load(CKTcircuit *c,int it){
    if(nx_gate||ns_tr)nx_noncon=c->CKTnoncon;
    if(h2tran&&ns_tr&&it==0&&nx_ready==1)memcpy(nx_t.source,c->CKTrhs+122,5*sizeof(double));
    if(!nx_active||nx_ready!=1||nx_attempt!=ns_seq||it!=nx_pos)return;
    nx_proof.noncon=c->CKTnoncon;
    memcpy(nx_proof.raw,c->CKTmatrix->SMPkluMatrix->KLUmatrixAx,NZ*sizeof(double));
    memcpy(nx_proof.raw+NZ,c->CKTrhs+1,NN*sizeof(double));
}
static int nx_ok(CKTcircuit *c){
    return nx_admitted_mode(c)&&nx_ready==1&&!c->CKTnodeDamping&&
       !c->CKTbypass&&c->CKTsrcFact==nx_src&&sc_ready&&hh_dirty&&
       (h2m->CKTmode==c->CKTmode||(h2tran&&(h2m->CKTmode&MODETRAN)&&
        (h2m->CKTmode&(MODEINITPRED|MODEINITTRAN))))&&
       nx_src==1.&&!h2resync&&!h2m->bad&&ns_ix==nx_layout.idx&&
       nx_exact_layout(c->CKTmatrix->SMPkluMatrix);
}
static void nx_compare(CKTcircuit*,int);
static void nx_report_gpu(void);
void nx_after_solve(CKTcircuit *c,int it){
    if(ns_gpu)nx_compare(c,it);
    if(!nx_active)return;
    if(nx_attempt!=ns_seq||it!=nx_pos+1){nx_active=0;return;}
    NsCheck *p=&nx_proof;
    nx_pos=it;p->seq=ns_seq;p->it=it;p->special=nx_ok(c);
    memcpy(p->x,c->CKTrhs+1,sizeof(p->x));
    p->hd=nx_fingerprint(nx_d(),H2IN,H2IN);
    p->hr=nx_fingerprint(nx_r(),H2OUT,NC+1);
    nx_tag(NS_REF);nx_write(p,sizeof(*p));
    nx_active=it<nx_in.step+nx_in.limit&&p->special;
}
static int nx_capture_caps(CKTcircuit *c){
    if(!nx_initialized_tr){
        KLUmatrix *a=c->CKTmatrix->SMPkluMatrix;
        int kind=CKTtypelook("Capacitor"),count=0;
        if(kind<0||kind>=DEVmaxnum)return 0;
        for(CAPmodel *m=(CAPmodel*)c->CKThead[kind];m;m=CAPnextModel(m)){
            for(CAPinstance *cap=CAPinstances(m);cap;cap=CAPnextInstance(cap)){
                if(count>=3)return 0;
                NsCap *d=nx_t.caps+count;
                d->node[0]=cap->CAPposNode;d->node[1]=cap->CAPnegNode;
                if(d->node[0]<=0||d->node[0]>121||d->node[1]<=0||d->node[1]>121)return 0;
                d->pos[0]=nx_target(cap->CAPposPosPtr,a);
                d->pos[1]=nx_target(cap->CAPnegNegPtr,a);
                d->pos[2]=nx_target(cap->CAPposNegPtr,a);
                d->pos[3]=nx_target(cap->CAPnegPosPtr,a);
                for(int j=0;j<4;j++)if(d->pos[j]<0)return 0;
                d->multiplier=cap->CAPm;d->value=cap->CAPcapac;
                nx_cap_index[count++]=cap->CAPqcap;
            }
        }
        if(count!=3)return 0;
        nx_initialized_tr=1;
    }
    for(int k=0;k<3;k++){
        nx_t.caps[k].charge=c->CKTstate1[nx_cap_index[k]];
        nx_t.caps[k].current=c->CKTstate1[nx_cap_index[k]+1];
    }
    return 1;
}
static void nx_input(CKTcircuit *c,int it,int len,NsState *s,int cached){
    s->h=*h2m;s->diag=c->CKTdiagGmin;s->step=it;s->limit=len;s->seq=ns_seq;s->flags=0;
    memcpy(s->x,c->CKTrhs+1,sizeof(s->x));
    const double *data=nx_was_pred&&nx_staged==2?nx_in.D:nx_d();
    if(!cached)memcpy(s->D,data,sizeof(s->D));
    else for(int tile=0;tile<NP;tile+=H2T){
        int off=tile*H2IN+H2M*H2T;
        memcpy(s->D+off,data+off,(H2IN-H2M)*H2T*sizeof(double));
    }
    if(h2tran){
        s->h.CKTmode=257;s->h.version=0;s->transient=nx_t;
        if(ns_tr==2)s->flags=NS_PREFIX;
        if(ns_tr>=3)s->flags=NS_PROPOSE;
        if(nx_was_pred){
            s->h.CKTmode=0x2001;s->flags|=NS_PRED;
            memcpy(s->x,c->CKTrhsOld+1,sizeof(s->x));
        }
    }else if(nx_dcpass==1)s->flags=NS_PREFIX;
    else if(nx_dcpass==2&&c->CKTmode==288&&!c->CKThadNodeset)s->flags=NS_PROPOSE;
}
static int nx_dispatch(CKTcircuit*,int,int);
int nx_post(CKTcircuit *c,int it,int budget){
    if(h2tran&&!nx_wants_tr)return 0;
    if(ns_capture&&ns_tr&&!h2tran)return 0;
    if(!nx_admitted_mode(c)||nx_attempt==ns_seq||ns_retry||it<(h2tran?nx_start_tr:ns_begin_at)||it>budget-2)return 0;
    if(!nx_ok(c)){nx_unavailable++;return 0;}
    if(h2tran){
        if((ns_tr>1)&&(c->CKTniState&NISHOULDREORDER))return 0;
        if(nx_noncon<nx_tgate||!nx_capture_caps(c)){nx_ineligible_tr++;return 0;}
        nx_tried_tr++;
    }
    if(!h2tran&&nx_gate&&ns_kind!=1){
        int issue=nx_noncon>=nx_gate;
        if(!issue&&it>=12){
            for(int j=0;j<NN;j++)if(nx_layout.type[j]&&fabs(c->CKTrhs[j+1]-c->CKTrhsOld[j+1])>16.){
                issue=1;break;
            }
        }
        if(!issue&&it<30){nx_filters++;return 0;}
        if(!issue&&it>=30){nx_attempt=ns_seq;nx_veto++;return 0;}
    }
    int n=budget-it-1;if(n>ns_rounds)n=ns_rounds;
    if(h2tran&&n>nx_span)n=nx_span;
    nx_eligible++;nx_attempt=ns_seq;
    if(ns_capture){
        nx_pos=it;nx_active=1;nx_input(c,it,n,&nx_in,0);
        nx_tag(NS_START);nx_write(&nx_in,sizeof(nx_in));
        return 0;
    }
    return nx_dispatch(c,it,n);
}
void nx_summary(void){
    nx_report_gpu();
    if(ns_tr)fprintf(stderr,"NXEXT eligible_tr=%d cap=%d ineligible_tr=%d\n",nx_tried_tr,nx_initialized_tr,nx_ineligible_tr);
    if(ns_tr>=4)fprintf(stderr,"NXEXT predictor=%d predictor_ok=%d predictor_retry=%d\n",nx_predcount,nx_predok,nx_predretry);
    if(nx_dump){
        nx_tag(NS_END);if(fclose(nx_dump))_exit(106);
    }
    fprintf(stderr,"NRUN init=%d eligible=%d unavailable=%d filter=%d veto=%d\n",nx_ready,nx_eligible,nx_unavailable,nx_filters,nx_veto);
}
