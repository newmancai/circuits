/* A local transient rescue. No row numbers or reference information.
   An unsuccessful attempt still goes through the original rejection path.
   NIiter, NIconvTest and CKTtrunc own all acceptance decisions. */
#include <stdlib.h>
#include <stdint.h>
#include <math.h>
#include <sys/mman.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <sys/prctl.h>
#include <errno.h>
#include <signal.h>
#include <fcntl.h>
extern int ns_ix,ns_retry;
static double *nt_redo;
static int nt_policy,nt_div,nt_before,nt_after,nt_refined,nt_slot=-1;
static double nt_target,nt_from,nt_until,nt_origin;
static int nt_ceiling,nt_alert;
static double nt_alert_start,nt_alert_at;
static int nt_workmark,nt_failmark,nt_windows,nt_chunks,nt_dense;
static double nt_timemark,nt_budget_origin;
static int nt_has_origin;
static int nt_tight=-1;
static int nt_branch,nt_restored;
static int nt_mode,nt_hold,nt_trigger,nt_horizon,nt_newton,nt_window,nt_init,nt_debug;
static int nt_calls,nt_noncon,nt_steps,nt_rises,nt_fired,nt_first,nt_max,nt_total,nt_rejected;
static int nt_mix_hits,nt_seen,nt_firstord,nt_attempt,nt_capped;
static double nt_min,nt_when,nt_mix,nt_prev[126],nt_res[126];
static int nt_int(const char *k,int d){const char *v=getenv(k);return v?atoi(v):d;}
void nt_batch(void){
    if(!getenv("NS_REGRID"))return;
    nt_redo=mmap(NULL,200*sizeof(double),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if(nt_redo==MAP_FAILED)exit(109);
}
static void nt_restrict(CKTcircuit *c){
    /* Optional accuracy study. Keep the default time-grid path intact.
       Lowering TRTOL makes the native local truncation test more demanding.
       Leave the nonlinear convergence test, maximum step and source events
       alone. This setting applies to all instances, including retries. */
    if(nt_tight<0){
        nt_tight=nt_int("NS_TIGHT",0);
        if(nt_tight<0||nt_tight>3)exit(109);
        if(nt_tight){
            fprintf(stderr,"NXACC prior_trtol=%.17g bound=%d\n",c->CKTtrtol,nt_tight);
            if(c->CKTtrtol>nt_tight)c->CKTtrtol=nt_tight;
        }
    }
    if(!nt_redo)return;
    if(nt_slot<0){
        nt_slot=ns_ix;
        if(nt_slot<0||nt_slot>=100)exit(109);
        nt_policy=nt_int("NS_REGRID",0);
        nt_div=nt_int("NS_DIV",16);
        nt_before=nt_int("NS_LEFT",4);
        nt_after=nt_int("NS_RIGHT",6);
        nt_ceiling=nt_int("NS_CEILING",4096);
        nt_chunks=nt_int("NS_CHUNKS",8);
        if(nt_policy<0||nt_policy>11||nt_div<2||nt_div>256||nt_ceiling<128||nt_chunks<1||nt_chunks>1024||
           nt_before<1||nt_before>512||nt_after<1||nt_after>512)exit(109);
        nt_target=nt_redo[nt_slot];
        if(nt_target>0.){
            nt_from=nt_target-c->CKTmaxStep*nt_before;
            nt_until=nt_target+c->CKTmaxStep*nt_after;
            if(nt_policy==2||nt_policy==4){nt_from=-1.;nt_until=c->CKTfinalTime;}
            if(nt_policy>=5)nt_from=nt_redo[100+nt_slot]-c->CKTmaxStep*nt_before;
            if((nt_policy==3||nt_policy==4||nt_policy>=6)&&c->CKTtrtol>1.)c->CKTtrtol=1.;
        }
    }
    if(nt_target>0.&&c->CKTtime+c->CKTdelta>=nt_from&&c->CKTtime<=nt_until&&
       c->CKTdelta>c->CKTmaxStep/nt_div){
        c->CKTdelta=c->CKTmaxStep/nt_div;
        nt_refined++;
    }
}
static void nt_end(void){
    if(nt_branch||nt_restored)fprintf(stderr,"NXEXT saved_dc=1 resumed_dc=%d\n",nt_restored);
    if(nt_policy)fprintf(stderr,"NXEXT regrid=%d restarted=%d limits=%d trigger_at=%.17g before=%.17g after=%.17g\n",
        nt_policy,nt_target>0.,nt_refined,nt_target,nt_from,nt_until);
    fprintf(stderr,"NXEXT rescue=%d actions=%d episodes=%d failed_newton=%d local_failures=%d trials=%d nwork=%d first_step=%d first_time=%.17g min_step=%.17g longest=%d mixed=%d be=%d capsteps=%d\n",
        nt_mode,nt_steps,nt_rises,nt_noncon,nt_rejected,nt_calls,nt_total,nt_first,nt_when,nt_min,nt_max,nt_mix_hits,nt_firstord,nt_capped);
}
static void nt_start(CKTcircuit *c){
    if(!nt_init){
        nt_init=1;
        extern int ns_retry;
        nt_mode=ns_retry?0:nt_int("NS_MEND",0);
        nt_debug=nt_int("NS_LOGSTEP",0);
        nt_trigger=nt_int("NS_TRIP",3);
        nt_horizon=nt_int("NS_HOLD",8);
        nt_newton=nt_int("NS_MAXIT",32);
        nt_window=nt_int("NS_WINDOW",12);
        nt_mix=nt_int("NS_ALPHA",50)*.01;
        if(nt_mode<0||nt_mode>31||nt_trigger<1||nt_trigger>32||nt_window<nt_trigger||nt_window>32||
           nt_horizon<1||nt_newton<3||nt_newton>100||!(nt_mix>0.&&nt_mix<1.))exit(109);
        nt_min=1.;
        if((nt_mode||nt_debug||nt_policy)&&atexit(nt_end))exit(113);
    }
    if(!nt_mode&&!nt_debug&&!nt_policy)return;
    nt_seen=0;
    nt_calls++;
    if(c->CKTdelta<nt_min)nt_min=c->CKTdelta;
    nt_attempt=nt_hold>0&&nt_mode&&c->CKTintegrateMethod==TRAPEZOIDAL&&
        (c->CKTmode&MODETRAN)&&!(c->CKTmode&MODEUIC)&&c->CKTkluMODE&&c->CKTmaxEqNum==127;
    if(nt_attempt){
        nt_steps++;nt_hold--;
        if(nt_mode&1){c->CKTorder=1;nt_firstord++;}
        if(nt_mode&2)nt_capped++;
    }
}
static int nt_budget(int cap){
    if(nt_attempt&&(nt_mode&2)&&(!cap||nt_newton<cap))return nt_newton;
    return cap;
}
/* Policy 7 never preempts the native trajectory. It records the stressful
   interval and acts only at the simulator's terminal timestep error. Policy
   8 also allows a bounded overrun from that first alert. The retry is cold
   unless the optional time-zero checkpoint was explicitly requested. */
static void nt_reintegrate(CKTcircuit *c,int terminal){
    if(!nt_policy||nt_target>0.||ns_retry||nt_slot<0||nt_slot>=100||!nt_redo)return;
    double when=nt_alert?nt_alert_at:c->CKTtime;
    double left=nt_alert?nt_alert_start:(nt_has_origin?nt_origin:when);
    if(!(when>0.)||!isfinite(when)||!isfinite(left))return;
    nt_redo[100+nt_slot]=left;
    nt_redo[nt_slot]=when;
    fprintf(stderr,"NREGRID at=%.17g dt=%.17g trigger=%d work=%d terminal=%d alert_work=%d now=%.17g\n",
            when,c->CKTdelta,nt_calls,nt_total,terminal,nt_alert,c->CKTtime);
    if(nt_branch){fflush(stderr);_exit(91);}
    exit(97);
}
static void nt_observe(CKTcircuit *c,int rc,int it){
    if(!nt_mode&&!nt_debug&&!nt_policy)return;
    static uint32_t failures;
    failures=(failures<<1)|(rc!=0);
    nt_total+=it;
    nt_noncon+=rc!=0;nt_rejected+=(nt_attempt&&rc!=0);
    if(it>nt_max)nt_max=it;
    unsigned n=__builtin_popcount(failures&(UINT32_MAX>>(32-nt_window)));
    if(nt_debug)fprintf(stderr,"NSTEP %d %.17g %.17g %d %d %d %d %d %d\n",
        nt_calls,c->CKTtime,c->CKTdelta,c->CKTorder,it,rc,nt_attempt,n,nt_mix_hits);
    if(rc&&nt_policy&&(!nt_has_origin||c->CKTtime-nt_origin>16.*c->CKTmaxStep)){
        nt_has_origin=1;
        nt_origin=c->CKTtime-c->CKTdelta;
    }
    if(rc&&nt_policy&&nt_target==0.&&!ns_retry&&n>=(unsigned)nt_trigger&&c->CKTtime>0.){
        /* Never edit an accepted solution in place. End this child, mark
           just this row and let the batch supervisor restart it from DC. */
        if(!nt_alert||c->CKTtime-nt_alert_at>16.*c->CKTmaxStep){
            nt_alert=nt_total;nt_alert_start=nt_origin;nt_alert_at=c->CKTtime;
            nt_workmark=nt_total;nt_timemark=c->CKTtime-c->CKTdelta;nt_failmark=nt_noncon;nt_dense=0;
            nt_budget_origin=nt_timemark;
        }
        if(nt_policy<=6)nt_reintegrate(c,0);
    }
    if(nt_policy==8&&nt_alert&&nt_total-nt_alert>=nt_ceiling)nt_reintegrate(c,0);
    /* Work is measured in actual Newton solves. Before LTE acceptance the
       last confirmed time is the start of this attempted step. Compare
       progress with the requested spacing, never with another instance.
       Do not classify a single stiff edge, a trial that is still making
       progress, or a quiet region with many accepted short steps as a stall.
       This is a recovery heuristic, not a proof of future divergence. */
    if(nt_policy>=9&&nt_alert&&nt_target==0.&&!ns_retry){
        const int maximum=c->CKTtranMaxIter>100?c->CKTtranMaxIter:100;
        const int work=nt_total-nt_workmark;
        if(work>=(int64_t)nt_chunks*maximum){
            double t=c->CKTtime-c->CKTdelta;
            double progress=t-nt_timemark;
            double spacing=fmin(c->CKTstep,c->CKTmaxStep);
            int failed=nt_noncon-nt_failmark;
            int stalled=failed>=nt_trigger&&spacing>0.&&progress>=-c->CKTdelmin&&progress<spacing;
            /* A highly oscillatory trajectory can keep advancing by several
               output spacings in each window and still cost millions of solves.
               Use the maximum step of the alternative integration as the
               physical scale. Require two consecutive dense failing windows.
               An isolated stiff edge does not satisfy this second condition. */
            if(nt_policy>=10){
                int dense=failed>=nt_trigger&&progress>=-c->CKTdelmin&&progress<c->CKTmaxStep/nt_div;
                nt_dense=dense?nt_dense+1:0;
                if(nt_dense>=2){
                    fprintf(stderr,"NDENSITY work=%d failures=%d progress=%.17g refined=%.17g windows=%d\n",
                        work,failed,progress,c->CKTmaxStep/nt_div,nt_dense);
                    stalled=1;
                }
            }
            /* A rate test over the full episode is robust to irregular
               progress. Charge a complete refined window as a restart
               cost plus a nominal full Newton budget for each refined
               step advanced since the alarm. Adaptive integration can
               subdivide further, so this is a cost comparison, not a
               convergence or runtime bound. A quiet episode never fires. */
            if(nt_policy==11&&!stalled&&failed>=nt_trigger&&t>=nt_budget_origin&&c->CKTmaxStep>0.){
                double distance=(t-nt_budget_origin)/c->CKTmaxStep;
                double estimate=maximum*ceil((nt_before+nt_after+distance)*nt_div);
                if(nt_total-nt_alert>estimate){
                    fprintf(stderr,"NBUDGET effort=%d allowance=%.0f elapsed=%.17g\n",
                            nt_total-nt_alert,estimate,t-nt_budget_origin);
                    stalled=1;
                }
            }
            ++nt_windows;
            if(nt_debug||stalled)fprintf(stderr,"NSTAGNATION window=%d at=%.17g dt=%.17g work=%d failures=%d spacing=%.17g fire=%d\n",
                nt_windows,t,progress,work,failed,spacing,stalled);
            if(stalled)nt_reintegrate(c,0);
            nt_workmark=nt_total;nt_timemark=t;nt_failmark=nt_noncon;
        }
    }
    if(rc&&nt_mode&&n>=(unsigned)nt_trigger){
        if(!nt_fired){nt_when=c->CKTtime;nt_first=nt_calls;nt_fired=1;}
        if(!nt_hold)nt_rises++;
        nt_hold=nt_horizon;
    }
}
/* A depth-one residual mixture in the 121 voltage coordinates. Apply the
   resulting scalar to every unknown, only after a failed convergence test.
   Re-evaluate the full model at the changed iterate before any acceptance. */
void nt_change(CKTcircuit *c,int it){
    if(!nt_attempt||!(nt_mode&12)||!(c->CKTmode&MODEINITFLOAT)||it<2||c->CKTnodeDamping)return;
    double y[126],r[126],num=0.,den=0.,z=0.;
    for(int j=0;j<126;j++){
        y[j]=c->CKTrhs[j+1];r[j]=y[j]-c->CKTrhsOld[j+1];
        if(!isfinite(y[j])||!isfinite(r[j]))return;
        if(j<121&&nt_seen){
            double h=r[j]-nt_res[j];
            num+=h*r[j];den+=h*h;z+=r[j]*nt_res[j];
        }
    }
    if(nt_seen&&it>=4&&z<0.&&isfinite(den)&&den>0.){
        double alpha=nt_mode&8?nt_mix:fmin(.75,fmax(0.,num/den));
        if(alpha>0.&&isfinite(alpha)){
            for(int j=0;j<126;j++){
                double other=(nt_mode&8)?c->CKTrhsOld[j+1]:nt_prev[j];
                c->CKTrhs[j+1]=y[j]+alpha*(other-y[j]);
            }
            nt_mix_hits++;
        }
    }
    memcpy(nt_res,r,sizeof(r));memcpy(nt_prev,y,sizeof(y));nt_seen=1;
}
static double nt_growth(CKTcircuit *c,double step){
    if(nt_attempt&&(nt_mode&16)&&step>1.4*c->CKTdelta)return 1.4*c->CKTdelta;
    return step;
}
/* At time zero no transient samples exist. The supervisor retains an
   isolated, solved circuit. A failed child must request re-integration
   explicitly. All other failures still take the full cold path. */
static void nt_snapshot(CKTcircuit *c){
    extern void nx_snapshot_role(int);
    extern int ns_tr,ns_capture;
    extern FILE *rawfileFp;
    if(!nt_redo||ns_tr||ns_capture||ns_retry||ns_ix<0||ns_ix>=100||nt_redo[ns_ix]||
       !nt_int("NS_RESUME",0)||!rawfileFp||c->CKTtime!=0.||fflush(NULL))return;
    int out=fileno(rawfileFp);off_t pos=ftello(rawfileFp);
    struct stat info;
    if(pos<0||pos>65536||fstat(out,&info)||!S_ISREG(info.st_mode)||info.st_size!=pos)return;
    /* The header may contain mutable plot fields. Preserve even those. */
    char name[64];snprintf(name,sizeof(name),"test_%03d.raw",ns_ix+1);
    int in=open(name,O_RDONLY|O_NOFOLLOW);
    if(in<0)return;
    unsigned char header[65536];struct stat src;
    int ok=!fstat(in,&src)&&src.st_dev==info.st_dev&&src.st_ino==info.st_ino&&pread(in,header,pos,0)==pos;
    close(in);if(!ok)return;
    pid_t parent=getpid(),kid=fork();
    if(kid<0)return;
    if(!kid){
        if(prctl(PR_SET_PDEATHSIG,SIGKILL)||getppid()!=parent)_exit(97);
        nx_snapshot_role(0);
        nt_branch=1;return;
    }
    int status=0;pid_t ret;
    do{ret=waitpid(kid,&status,0);}while(ret<0&&errno==EINTR);
    if(ret!=kid||!WIFEXITED(status)||WEXITSTATUS(status)!=91||nt_redo[ns_ix]<=0.){
        nx_snapshot_role(1);
        _exit(ret==kid&&WIFEXITED(status)?WEXITSTATUS(status):97);
    }
    if(ftruncate(out,pos)||pwrite(out,header,pos,0)!=pos||lseek(out,pos,SEEK_SET)!=pos||
       fseeko(rawfileFp,pos,SEEK_SET))exit(97);
    nt_restored=1;
    fprintf(stderr,"NRESUME at=%.17g\n",nt_redo[ns_ix]);
}
