/* Piecewise estimate of the number of steps needed on the donor trajectory.
   The published data are monotonically timestamped, immutable intervals.
   No model state, voltage or output ever travels on the transient channel.
   One producer per medoid, consumers wait for the requested physical time,
   never for a decision selected by host speed or GPU load. */
#define NG_BINS 2048
#define NG_END 0x40000000
typedef struct {double t,h;int rejected;} NgTick;
typedef struct {int pub,sleepers;NgTick step[NG_BINS];} NgTrail;
static NgTrail *ng_map;
static int ng_style,ng_prev_rej,ng_at,ng_used,ng_asks,ng_sent,ng_limited,ng_relaxed,ng_guard;
static uint64_t ng_wait_ns;
static void ng_plan(int count){
    ng_style=nb_get("NS_GUIDE",0);
    if(!ng_style)return;
    if(ng_style<1||ng_style>9||nb_get("NS_REGRID",0)||!nb_signal)_exit(109);
    ng_map=mmap(NULL,sizeof(NgTrail)*count,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if(ng_map==MAP_FAILED)_exit(109);
}
static void ng_signal(NgTrail *s,int next){
    __atomic_store_n(&s->pub,next,__ATOMIC_SEQ_CST);
    if(__atomic_load_n(&s->sleepers,__ATOMIC_SEQ_CST)>0)
        if(syscall(SYS_futex,&s->pub,FUTEX_WAKE,INT_MAX,NULL,NULL,0)<0)_exit(109);
}
static void ng_done(void){
    if(!ng_map||!nb_root||ns_retry)return;
    NgTrail *s=ng_map+nb_id;
    int n=__atomic_load_n(&s->pub,__ATOMIC_RELAXED);
    if(!(n&NG_END))ng_signal(s,n|NG_END);
}
static void ng_summary(void){
    ng_done();
    fprintf(stderr,"NXEXT guide=%d recorded=%d consulted=%d hints=%d limited=%d relaxed=%d waitguide=%llu exhausted=%d\n",
            ng_style,ng_sent,ng_asks,ng_used,ng_limited,ng_relaxed,(unsigned long long)ng_wait_ns,ng_guard);
}
/* For the no-hint control (9) the leader has the same CPU placement. */
int ng_cpu_lead(void){return ng_map&&nb_root&&!ns_retry;}
void ng_record(double t,double end,int rej){
    if(!ng_cpu_lead()||t<=0.)return;
    NgTrail *s=ng_map+nb_id;
    int n=__atomic_load_n(&s->pub,__ATOMIC_RELAXED);
    if(n&NG_END)return;
    if(n>=NG_BINS||!isfinite(t)||!(t>(n?s->step[n-1].t:0.))){ng_guard++;ng_done();return;}
    s->step[n]=(NgTick){t,t-(n?s->step[n-1].t:0.),rej-ng_prev_rej};
    ng_prev_rej=rej;ng_sent++;
    ng_signal(s,n+1);
    if(t>=end*(1.-1.e-13)||n+1==NG_BINS)ng_done();
}
static int ng_cover(NgTrail *s,double t){
    uint64_t start=0;
    for(;;){
        int state=__atomic_load_n(&s->pub,__ATOMIC_ACQUIRE),n=state&~NG_END;
        if((n&&s->step[n-1].t>=t)||(state&NG_END)){
            if(start)ng_wait_ns+=rc_clock()-start;
            return n;
        }
        if(!start)start=rc_clock();
        if(rc_clock()-start>10000000000ull){fprintf(stderr,"GUIDE_TIMEOUT %d %d %.16g\n",nb_id,ns_ix,t);_exit(109);}
        __atomic_add_fetch(&s->sleepers,1,__ATOMIC_SEQ_CST);
        if(__atomic_load_n(&s->pub,__ATOMIC_SEQ_CST)==state){
            struct timespec timeout={0,200000000};
            if(syscall(SYS_futex,&s->pub,FUTEX_WAIT,state,&timeout,NULL,0)<0&&
               errno!=EAGAIN&&errno!=EINTR&&errno!=ETIMEDOUT)_exit(109);
        }
        __atomic_sub_fetch(&s->sleepers,1,__ATOMIC_SEQ_CST);
    }
}
double ng_propose(double t,double maxworld,double previous,double proposal,double local,double hmax,int order){
    if(!ng_map||nb_root||!nb_seeded||ns_retry||ng_style==9||order!=2||
       !(proposal>0.)||!isfinite(proposal)||!(local>0.)||!isfinite(local)||!(previous>0.))return proposal;
    /* Source breakpoints are always handled outside this routine by NGSPICE.
       Do not extrapolate across the final interval or consult the donor
       when approaching the maximum timestep on a settled segment. */
    if(t+proposal>=maxworld||proposal>=hmax*.999||t<=0.)return proposal;
    double end=t+proposal;
    NgTrail *s=ng_map+nb_id;
    int n=ng_cover(s,end);
    ng_asks++;
    while(ng_at<n&&s->step[ng_at].t<=t)ng_at++;
    if(ng_at==n||s->step[n-1].t<end){ng_guard++;return proposal;}
    /* Count donor intervals fractionally, including partial endpoints.
       Only intervals intersecting [t,t+proposal] are examined. */
    double units=0.,left=t;
    int event=0;
    for(int j=ng_at;j<n&&left<end;j++){
        NgTick a=s->step[j];
        double hi=fmin(a.t,end);
        double portion=(hi-left)/a.h;
        if(portion>.125&&a.rejected>0)event=1;
        units+=portion;left=hi;
    }
    ng_used++;
    if(ng_style==8||!(units>0.)||!isfinite(units))return proposal;
    double x=proposal;
    int method=ng_style&3;
    /* 1 anticipates donor rejections, 2 also avoids skipping many
       donor intervals, 3 tracks the local density more conservatively. */
    double target=method==3?1.125:(event?1.0:1.45);
    if((method==1&&event)||(method>=2&&(event||proposal>previous))){
        if(units>target*1.10)
            x=proposal*fmax(.6,target/units);
    }
    /* A larger proposal is legal only with spare device LTE allowance.
       The first accepted history and the current point remain unchanged. */
    if((ng_style&4)&&!event&&units<.70&&proposal>=1.99*previous&&local>proposal){
        double hint=proposal*fmin(1.6,.85/units);
        x=fmax(x,fmin(fmin(local,hmax),hint));
    }
    ng_limited+=x<proposal;ng_relaxed+=x>proposal;
    return x;
}
