/* Controller for the actual DC attempts of a single NGSPICE circuit.
   Each process inherits its options from the unsolved parser parent.
   An abbreviated attempt always means *rejection*, never convergence. */
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
static int ns_nice_applied;
static int ns_roots,ns_width,ns_denied;
int ns_admission(int roots,int cpus){
    ns_width=getenv("NS_WIDTH")?atoi(getenv("NS_WIDTH")):0;
    if(ns_width<0||ns_width>100)exit(109);
    ns_roots=roots;
    ns_denied=ns_width&&roots<ns_width&&getenv("NS_GPU");
    if(ns_denied&&cpus>16)return 16;
    return cpus;
}
extern int ns_gpu;
extern void nx_phase(int);
extern int nx_choose_tr(void);
extern int nx_fast_priority(void);
extern int ns_tr;
void ns_transient(void){
    if(ns_gpu>=3)nx_phase(3);
    extern int ng_cpu_lead(void);
    int burst=ns_gpu&&ns_tr&&!ng_cpu_lead()&&nx_choose_tr();
    if(ns_gpu&&ns_tr&&!burst)ns_tr=0;
    if(ns_denied||ns_nice_applied||!getenv("NS_NICE"))return;
    int val=atoi(getenv("NS_NICE"));
    if(burst&&getenv("NS_TRNICE")&&nx_fast_priority())val=atoi(getenv("NS_TRNICE"));
    if(val<0||val>19)exit(109);
    if(val&&setpriority(PRIO_PROCESS,0,val))exit(109);
    ns_nice_applied=1;
}
int ns_policy,ns_trace,ns_ix=-1,ns_retry;
int ns_kind,ns_seq,ns_capture,ns_gpu,ns_begin_at,ns_rounds,ns_backend,ns_direct,ns_tr;
static int ns_entered,ns_rejected,ns_prevented,ns_dynamic,ns_failed,ns_total;
static int ns_aborted,ns_long,ns_count,ns_ntran,ns_calls,ns_limited,ns_voltages;
static int ns_nodes[128];
/* Optional DC continuation guard. Supply scale is a property of this
   schema-checked 1.8-V testbench. No threshold declares convergence. */
static int ns_guard,ns_guarded,ns_overrun,ns_stall,ns_turns;
static double ns_record;
extern int nb_cpu_anchor(void);
static double ns_voltage_cap,ns_largest;
/* Optional direct-current consistency check for a seeded target only.
   The original NIiter test still has to pass. Ask for another assembly
   in that same iteration loop, with the target's own bias and stamps.
   A failed iteration limit uses the existing cold-start recovery. */
static int ns_cert,ns_reloads,ns_tested;
static double ns_first_v,ns_first_i,ns_final_v,ns_final_i;
int ns_recheck_dc(CKTcircuit *c){
    extern int nb_target_active(void);
    if(!ns_cert||!nb_target_active()||ns_retry||c->CKTnoncon)return 0;
    double mv=0.,mi=0.;
    for(CKTnode *v=c->CKTnodes;v;v=v->next){
        int i=v->number;
        if(i==0)continue;
        if(i<0||i>126)exit(97);
        double d=fabs(c->CKTrhs[i]-c->CKTrhsOld[i]);
        if(!isfinite(d))exit(97);
        if(v->type==SP_VOLTAGE){if(d>mv)mv=d;}else if(d>mi)mi=d;
    }
    if(!ns_tested){ns_first_v=mv;ns_first_i=mi;}
    ns_final_v=mv;ns_final_i=mi;ns_tested++;
    int again=ns_tested==1;
    if(ns_cert==2)again|=mv>c->CKTvoltTol||mi>c->CKTabstol;
    if(ns_cert==3)again=mv>c->CKTvoltTol||mi>c->CKTabstol;
    if(ns_cert==4)again=ns_tested<=2;
    ns_reloads+=again;
    return again;
}
static void ns_report(void){
    if(ns_guard)fprintf(stderr,"NXEXT guard=%d abandoned=%d ceiling=%d attempts=%d\n",ns_guard,ns_turns,ns_prevented,ns_entered);
    if(ns_cert)fprintf(stderr,"NXEXT cert=%d reevaluated=%d tested=%d firstdv=%.17g firstdi=%.17g lastdv=%.17g lastdi=%.17g\n",
          ns_cert,ns_reloads,ns_tested,ns_first_v,ns_first_i,ns_final_v,ns_final_i);
    if(ns_roots)fprintf(stderr,"NXEXT roots=%d width=%d withheld=%d\n",ns_roots,ns_width,ns_denied);
    fprintf(stderr,"NEXTSP policy=%d attempt=%d early=%d budget=%d dynamic=%d fail=%d work=%d tangent=%d adjusted=%d vmax=%.12g\n",
        ns_policy,ns_entered,ns_rejected,ns_prevented,ns_dynamic,ns_failed,ns_total,ns_calls,ns_limited,ns_largest);
}
void ns_configure(int ix,int retry){
    ns_ix=ix;ns_retry=retry;
    ns_guard=!retry&&getenv("NS_GUARD")?atoi(getenv("NS_GUARD")):0;
    if(ns_guard<0||ns_guard>6)exit(109);
    ns_cert=!retry&&getenv("NS_CHECKDC")?atoi(getenv("NS_CHECKDC")):0;
    if(ns_cert<0||ns_cert>4)exit(109);
    ns_capture=!retry&&getenv("NS_DIR")!=NULL;
    if(ns_capture&&getenv("NS_ROWS")&&ix>=atoi(getenv("NS_ROWS")))ns_capture=0;
    ns_tr=!retry&&getenv("NS_TR")?atoi(getenv("NS_TR")):0;
    ns_gpu=(!retry&&!ns_denied&&getenv("NS_GPU"))?atoi(getenv("NS_GPU")):0;
    ns_backend=!!(ns_capture||ns_gpu);
    if(ns_backend){
        ns_begin_at=getenv("NS_BEGIN")?atoi(getenv("NS_BEGIN")):12;
        ns_rounds=getenv("NS_ROUNDS")?atoi(getenv("NS_ROUNDS")):84;
        if(ns_begin_at<4||ns_begin_at>90||ns_rounds<1||ns_rounds>96||(ns_capture&&ns_gpu))exit(109);
        extern void nx_summary(void);
        if(atexit(nx_summary))exit(113);
    }
    const char *p=getenv("NS_POLICY"),*v=getenv("NS_LIMIT");
    ns_policy=(p&&!retry)?atoi(p):0;
    if(ns_tr>=2&&getenv("NS_MEND"))exit(109);
    ns_direct=!ns_policy&&getenv("NS_DIRECT")&&atoi(getenv("NS_DIRECT"))>0;
    if(ns_gpu>=3)nx_phase(1);
    ns_trace=getenv("NS_TRACE")?atoi(getenv("NS_TRACE")):0;
    ns_voltage_cap=v?strtod(v,NULL):.1;
    if(!(ns_voltage_cap>0.&&ns_voltage_cap<=5.))exit(112);
    if(atexit(ns_report))exit(113);
}
static void ns_begin(CKTcircuit *c,int kind){
    if(!ns_voltages){
        for(CKTnode *p=c->CKTnodes;p;p=p->next)if(p->type==SP_VOLTAGE&&p->number>0){
            if(ns_voltages>=126||p->number>126)exit(111);
            ns_nodes[ns_voltages++]=p->number;
        }
    }
    ns_kind=kind;ns_seq=++ns_entered;ns_aborted=ns_long=ns_count=0;
    ns_guarded=ns_guard&&(ns_guard>3||nb_cpu_anchor());
    ns_overrun=ns_stall=0;ns_record=INFINITY;
}
static void ns_end(CKTcircuit *c,int status,int n){
    if(ns_kind==2){ns_dynamic++;ns_failed+=status!=0;}
    if(ns_trace)fprintf(stderr,"NDC %d %d %.17g %d %d %d\n",ns_entered,ns_kind,c->CKTdiagGmin,n,status,ns_aborted);
    ns_total+=n;ns_kind=0;
}
int ns_reject(CKTcircuit *c,int it,int maxiter,int tr){
    if(tr){
        if(ns_policy && ++ns_ntran>4096){
            fprintf(stderr,"NSTOP iterations=%d calls=%d\n",c->CKTstat->STATnumIter+it-1,ns_ntran-1);
            exit(97);
        }
        return 0;
    }
    if(!ns_kind||(!ns_trace&&ns_policy<4&&!ns_guarded))return 0;
    double top=0.,change=0.,sum=0.;
    int wild=0,where=0;
    for(int j=0;j<ns_voltages;j++){
        int k=ns_nodes[j];
        double v=c->CKTrhs[k],u=c->CKTrhsOld[k];
        if(!isfinite(v)||!isfinite(u))return 0;
        double a=fabs(v-u);
        if(a>change){change=a;where=k;}
        if(fabs(v)>top)top=fabs(v);
        sum+=a;
        wild+=fabs(v)>16.;
    }
    if(ns_trace>1)fprintf(stderr,"NIT %d %d %.12g %.12g %.12g %d %d %d %ld %d\n",
        ns_entered,it,top,change,sum,wild,where,c->CKTnoncon,(long)c->CKTmode,c->CKTniState);
    ns_long=change>128.?ns_long+1:0;
    ns_count=change>16.?ns_count+1:0;
    if(it>=maxiter)return 0;
    if(ns_guarded){
        double rail=1.8;
        int rule=(ns_guard-1)%3+1;
        double limit=rule==1?rail/sqrt(fmax(c->CKTreltol,1.e-10)):8.*rail;
        ns_overrun=top>limit?ns_overrun+1:0;
        if(change<.75*ns_record){ns_record=change;ns_stall=0;}else ns_stall++;
        /* Require a failed device check and more than one bad iterate.
           A single large overshoot is not sufficient reason to restart. */
        if(it>=4&&c->CKTnoncon&&(ns_overrun>=2||
              (rule==3&&ns_stall>=8&&change>rail&&top>2.*rail))){
            ns_rejected++;ns_aborted=1;ns_turns++;ns_prevented+=maxiter+1-it;return 1;
        }
    }
    if(ns_policy<4)return 0;
    if(ns_kind==1 && ns_policy==9 && it>=3){
        ns_rejected++;ns_aborted=1;ns_prevented+=maxiter+1-it;return 1;
    }
    if(it<8)return 0;
    int reject=0;
    if(ns_policy==4)reject=ns_kind==1 && ns_long>=4;
    if(ns_policy==5)reject=ns_long>=4;
    if(ns_policy==6)reject=ns_long>=4||ns_count>=8;
    if(ns_policy==7)reject=ns_kind==1 && ns_count>=8;
    if(ns_policy==8)reject=ns_kind==2 && ns_long>=4;
    if(ns_policy>=10 && ns_policy<=13){
        /* Deliberately distinguish the first attempt from an attempt that
           reuses the same numeric layout in a Gmin continuation. */
        double floor=c->CKTabstol/c->CKTvoltTol;
        if(ns_kind==1)reject=ns_count>=4;
        if(ns_kind==2 && ns_policy>10 && c->CKTdiagGmin>=floor)reject=ns_long>=4;
        if(ns_kind==1 && ns_policy==12)reject=1;
        if(ns_kind==2 && ns_policy==13 && c->CKTdiagGmin>=floor*c->CKTreltol)reject=ns_long>=4;
    }
    if(!reject)return 0;
    ns_rejected++;ns_aborted=1;ns_prevented+=maxiter+1-it;
    return 1;
}
/* Correct operating-point sensitivity wrt log(g) on existing diagonal
   entries of the actual KLU matrix. Never materialize a matrix inverse. */
static void ns_step(CKTcircuit *c,double old,double *factor){
    if(ns_policy<1||ns_policy>3||!c->CKTkluMODE||!(old>c->CKTdiagGmin&&*factor>1.))return;
    KLUmatrix *a=c->CKTmatrix->SMPkluMatrix;
    if(!a||a->KLUmatrixN!=126||a->KLUmatrixIsComplex)exit(97);
    double t[126],maxv=0.,step=log(*factor);
    for(int j=0;j<126;j++){
        if(a->KLUmatrixNodeCollapsingNewToOld[j+1]!=j+1)exit(97);
        t[j]=a->KLUmatrixDiag[j] ? -old*c->CKTrhsOld[j+1] : 0.;
    }
    if(!klu_solve(a->KLUmatrixSymbolic,a->KLUmatrixNumeric,126,1,t,a->KLUmatrixCommon))exit(97);
    ns_calls++;
    for(int j=0;j<126;j++)if(!isfinite(t[j]))exit(97);
    for(int j=0;j<ns_voltages;j++)maxv=fmax(maxv,fabs(t[ns_nodes[j]-1]));
    ns_largest=fmax(ns_largest,maxv*step);
    if((ns_policy&1)&&maxv*step>ns_voltage_cap){
        double use=fmax(ns_voltage_cap/maxv,.25*step);
        if(use<step){
            *factor=exp(use);c->CKTdiagGmin=old/ *factor;step=use;ns_limited++;
        }
    }
    if((ns_policy&2)&&maxv>0.){
        double scale=fmin(step,ns_voltage_cap/maxv);
        for(int j=0;j<126;j++)c->CKTrhsOld[j+1]-=t[j]*scale;
    }
}
