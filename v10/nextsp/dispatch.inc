#include "channel.h"
#include <time.h>
#include <linux/futex.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <errno.h>
static int nx_wake,nx_futexhit,nx_futextime,nx_pressure_wait,nx_last_wake=1,nx_wake_issued,nx_wake_events;
static NxChannel *nx_ch;
static int nx_transport,nx_retain,nx_repeat;
static int nx_home,nx_nap,nx_sleep_calls,nx_sleep_leads,nx_wake_early;
static uint64_t nx_lead_time,nx_busy_time;
static double nx_dc_ns,nx_tr_ns;
static uint64_t nx_elided_in,nx_elided_out;
static uint64_t nx_exact_same,nx_exact_rot,nx_exact_masks;
static int nx_key,nx_prev=-1,nx_poll,nx_pick,nx_keep,nx_try,nx_sent,nx_accept,nx_done;
static int nx_dropped,nx_fallback,nx_used,nx_change,nx_cache,nx_limit,nx_shadow,nx_pending;
static int nx_stops,nx_errors,nx_proof_count,nx_slow;
static int nx_gen,nx_reserve,nx_tail,nx_direct_work,nx_direct_submit;
static int nx_transchoice,nx_load_tr,nx_live_tr;
static int nx_hysteresis,nx_interval,nx_next,nx_on,nx_off,nx_cpu_steps,nx_batch_steps,nx_pressure;
static int nx_bank,nx_numa,nx_remote,nx_crossed;
static int nx_trsent,nx_trdone,nx_tracc,nx_trfail,nx_trexec,nx_trstop;
static uint64_t nx_trns;
static NsFinish nx_shadow_end;
static int nx_finaltr,nx_lastdc,nx_cutcount;
extern void nx_publish_solve(KLUmatrix*,const double*,const double*);
extern int nx_assert_solve(KLUmatrix*,const double*);
static uint64_t nx_ns,nx_setup_ns,nx_bytes,nx_ticks[5],nx_max_ns;
static uint64_t nx_clock(void){
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static int nx_param(const char *s,int fallback){const char *v=getenv(s);return v?atoi(v):fallback;}
static int nx_connect(void){
    const char *key=getenv("NS_CHANNEL");
    int gen=nx_param("NS_GEN",0);
    if(!key||gen<1||gen>10000000||ns_ix<0||ns_ix>=NREQ)return 0;
    int fd=open(key,O_RDWR|O_NOFOLLOW);
    struct stat info;
    if(fd<0||fstat(fd,&info)||info.st_uid!=getuid()||(info.st_mode&077)||
       !S_ISREG(info.st_mode)||info.st_size<(off_t)sizeof(NxChannel))return 0;
    NxChannel *g=mmap(NULL,sizeof(*g),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    close(fd);
    if(g==MAP_FAILED||__atomic_load_n(&g->magic,__ATOMIC_ACQUIRE)!=NX_CHANNEL_MAGIC||
       g->cards<1||g->cards>8||g->nslots>NX_MAX_JOBS||g->nslots<g->cards)return 0;
    nx_bank=nx_param("NS_BANK",0);
    nx_numa=nx_param("NS_NUMA",-1);nx_remote=nx_param("NS_REMOTE",0);
    if(nx_bank<0||nx_bank>=NX_BANKS||nx_remote<0||nx_remote>128)return 0;
    nx_ch=g;nx_key=gen*NREQ+ns_ix+1;nx_gen=gen;
    nx_wake=nx_param("NS_WAKE",0);
    if(nx_wake<0||nx_wake>5||((nx_wake&5)&&!(g->capabilities&4)))_exit(109);
    if((nx_wake&2)&&prctl(PR_SET_TIMERSLACK,1UL,0UL,0UL,0UL))_exit(109);
    nx_transport=nx_param("NS_PATCH",0);
    nx_nap=nx_param("NS_NAP",0);nx_home=nx_param("NS_HOME",0);
    if(nx_nap<0||nx_nap>7||nx_home<0||nx_home>2)_exit(109);
    if(nx_transport<0||nx_transport>15||(nx_transport&&!(g->capabilities&1))||
       ((nx_transport&12)&&(nx_transport&3)!=3)||((nx_transport&4)&&!(g->capabilities&2)))_exit(109);
    nx_reserve=nx_param("NS_RESERVE",512);
    nx_poll=nx_param("NS_POLL",40);nx_keep=nx_param("NS_STICK",2);
    nx_limit=nx_param("NS_CAP",NX_MAX_JOBS);nx_shadow=nx_param("NS_VERIFY",0);
    if(nx_poll<0||nx_poll>10000||nx_keep<0||nx_keep>100||nx_limit<1||nx_limit>NX_MAX_JOBS)_exit(109);
    return 1;
}
void nx_phase(int phase){
    if(!nx_ch&&!nx_connect())_exit(108);
    NxLive *v=&nx_ch->live[nx_bank*NREQ+ns_ix];
    __atomic_store_n(&v->phase,phase,__ATOMIC_RELEASE);
    __atomic_store_n(&v->gen,nx_gen,__ATOMIC_RELEASE);
}
/* Admission happens as each DC solve finishes. Jobs farther along the
   integration stay on CPU when too few other clients can hide PCIe time.
   Phase counts are advisory snapshots over independently progressing
   clients in this bank and generation. They do not guard correctness. */
/* Only decide at a new transient Newton solve, before device assembly.
   The optimizer sees stage and activity only, never reference results or
   future arrivals. Short-lived inaccurate counts affect placement only. */
static int nx_read_load(void){
    int pending=0;
    for(int i=0;i<NX_MAX_JOBS;i++){
        NxLive *r=nx_ch->live+i;
        int phase=__atomic_load_n(&r->phase,__ATOMIC_ACQUIRE);
        pending+=(phase==1||phase==2||phase==3||phase==5);
    }
    return pending;
}
int nx_fast_priority(void){
    if(!nx_min_load||!nx_param("NS_RANK",1))return 1;
    return nx_read_load()>=nx_min_load;
}
static int nx_route_step(void){
    int choice=nx_wants_tr;
    if(nx_next==0){
        int pending=nx_read_load();
        if(pending>nx_pressure)nx_pressure=pending;
        choice=pending>=(choice?nx_hysteresis:nx_min_load);
        nx_on+=choice&&!nx_wants_tr;
        nx_off+=!choice&&nx_wants_tr;
        nx_next=nx_interval;
    }
    nx_next--;
    if(choice)nx_batch_steps++;else nx_cpu_steps++;
    return choice;
}
extern int nb_cpu_anchor(void);
int nx_choose_tr(void){
    int n=nx_param("NS_POOL",100);
    if(!nx_ch&&ns_gpu==1&&nx_ready==1&&n>0){
        extern int nb_target_active(void);
        if((nb_target_active()||nb_cpu_anchor())&&!nx_connect())_exit(108);
    }
    if(!nx_ch||nx_ready!=1||nx_slow||n<1)return 0;
    nx_min_load=nx_param("NS_FLEET",0);
    if(nx_min_load){
        if(ns_gpu<3||nx_min_load<1||nx_min_load>NX_MAX_JOBS)_exit(109);
        /* The single-request runner owns exactly one bank. Avoid the phase
           monitor when it can never reach the promotion threshold. */
        if(nx_ch->nslots<nx_min_load&&nx_param("NS_RANK",1))return 0;
        nx_hysteresis=nx_param("NS_OFF",64);
        nx_interval=nx_param("NS_REFRESH",12);
        if(nx_hysteresis<1||nx_hysteresis>nx_min_load||nx_interval<1||nx_interval>1024)_exit(109);
        nx_wants_tr=0;
    }
    if(ns_gpu>=3&&n<100){
        nx_load_tr=0;nx_live_tr=0;
        for(int i=0;i<NREQ;i++){
            NxLive *r=nx_ch->live+nx_bank*NREQ+i;
            if(__atomic_load_n(&r->gen,__ATOMIC_ACQUIRE)!=nx_gen)continue;
            int phase=__atomic_load_n(&r->phase,__ATOMIC_ACQUIRE);
            if(phase==1||phase==2)nx_load_tr++;
            if(phase>=3)nx_live_tr++;
        }
        if(nx_load_tr<nx_param("NS_TMIN",16)||nx_live_tr>n)return 0;
    }
    nx_poll=nx_param("NS_TPOLL",nx_poll);
    if(nx_poll<0||nx_poll>10000)_exit(109);
    nx_transchoice=1;
    return 1;
}
/* Compare the estimated unhidden cost of a CUDA burst against the
   thread time for a similar number of CPU steps. A live DC client also
   has work to do after DC. Do not idle a queue of free CPUs at the tail. */
static int nx_profitable(int n,int it){
    int ready=0,blocked=0,tran=0;
    uint64_t sum=0,rounds=0;
    for(int i=0;i<NREQ;i++){
        NxLive *r=nx_ch->live+nx_bank*NREQ+i;
        if(__atomic_load_n(&r->gen,__ATOMIC_ACQUIRE)!=nx_gen)continue;
        int phase=__atomic_load_n(&r->phase,__ATOMIC_ACQUIRE);
        ready+=phase==1;blocked+=phase==2;tran+=phase==3||phase==5;
    }
    for(int j=0;j<nx_ch->cards;j++){
        NxCard *c=nx_ch->gpu+j;
        sum+=__atomic_load_n(&c->duration,__ATOMIC_RELAXED);
        rounds+=__atomic_load_n(&c->completed,__ATOMIC_RELAXED);
    }
    uint64_t compute=(nx_task_ns()-nx_anchorclock)/(it>0?it:1);
    if(compute<5000)compute=5000;
    if(compute>100000)compute=100000;
    double gpu_ns=rounds>64?(double)sum/rounds:85000.;
    double host_ns=(double)compute*n;
    double service=gpu_ns*n+25000.;
    int rest=ready+blocked-1;
    if(rest<0)rest=0;
    double overlap=(double)compute*(rest*nx_reserve+tran*(nx_reserve*.25))/16.;
    int issue=host_ns+overlap>=service;
    if(ns_trace)fprintf(stderr,"NXDECISION seq=%d ready=%d blocked=%d tran=%d host=%.0f overlap=%.0f gpu=%.0f send=%d\n",
        ns_seq,ready,blocked,tran,host_ns,overlap,service,issue);
    return issue;
}
static int nx_grab(int index){
    NxSlot *s=nx_ch->slot+index;
    int owner=0;
    if(!__atomic_compare_exchange_n(&s->owner,&owner,nx_key,0,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED))return 0;
    return 1;
}
static int nx_select(int n){
    NxChannel *g=nx_ch;
    int request=nx_bank*NREQ+ns_ix;
    if(ns_gpu==1||nx_home){
        int id=request%g->nslots;
        return nx_grab(id)?id:-1;
    }
    int order[8],cost[8];
    for(int i=0;i<g->cards;i++){
        int dev=(i+request)%g->cards;
        int c=__atomic_load_n(&g->gpu[dev].reserved,__ATOMIC_RELAXED);
        if(nx_prev>=0&&nx_prev%g->cards==dev)c-=nx_keep*n;
        if(nx_numa>=0&&g->gpu[dev].numa>=0&&g->gpu[dev].numa!=nx_numa)c+=nx_remote*n;
        int j=i;
        while(j>0&&c<cost[j-1]){
            order[j]=order[j-1];cost[j]=cost[j-1];j--;
        }
        order[j]=dev;cost[j]=c;
    }
    for(int j=0;j<g->cards;j++){
        int dev=order[j];
        if(__atomic_load_n(&g->gpu[dev].active,__ATOMIC_RELAXED)>=nx_limit)continue;
        if(nx_prev>=0&&nx_prev%g->cards==dev&&nx_grab(nx_prev))return nx_prev;
        int area=(g->nslots-1-dev)/g->cards+1;
        for(int a=0;a<area;a++){
            int id=dev+((request/g->cards+a)%area)*g->cards;
            if(nx_grab(id))return id;
        }
    }
    return -1;
}
static void nx_save(CKTcircuit *c,const NsState *s,int n){
    /* The next host CKTload recomputes the capacitors. Reproduce all
       writebacks from the MOS vector backend for MODEINITFLOAT. */
    memcpy(nx_d(),s->D,sizeof(s->D));
    for(int i=0;i<NM;i++){
        const double *d=s->D+H2BASE(i,H2IN);
        double *v=c->CKTstate0+nx_state[i];
        for(int j=0;j<=(h2tran?16:10);j++)v[j]=d[(H2M+j)*H2T];
        v[27]=d[(H2M+27)*H2T];
        if(h2tran){
            v[19]=d[(H2M+19)*H2T];
            v[21]=d[(H2M+21)*H2T];
            v[28]=d[(H2M+28)*H2T];
        }
    }
    if(h2tran)h2m->CKTmode=257;
    if(n&1){double *t=c->CKTrhs;c->CKTrhs=c->CKTrhsOld;c->CKTrhsOld=t;}
    c->CKTrhs[0]=0.;
    memcpy(c->CKTrhs+1,s->x,sizeof(s->x));
}
static void nx_finish(CKTcircuit *c,const NsState *s,const NsFinish *p){
    if(c->CKTmode!=257&&c->CKTmode!=288)_exit(108);
    c->CKTrhsOld[0]=0.;
    memcpy(c->CKTrhsOld+1,p->oldx,sizeof(p->oldx));
    if(h2tran)for(int j=0;j<3;j++)
        memcpy(c->CKTstate0+nx_cap_index[j],p->caps+2*j,2*sizeof(double));
    nx_publish_solve(c->CKTmatrix->SMPkluMatrix,p->raw,s->x);
    nx_final=1;
}
static void nx_compare(CKTcircuit *c,int it){
    if(!nx_pending)return;
    if(ns_seq!=nx_in.seq||it>nx_pending)_exit(107);
    if(it!=nx_pending)return;
    if(memcmp(nx_d(),nx_in.D,sizeof(nx_in.D))||memcmp(c->CKTrhs+1,nx_in.x,sizeof(nx_in.x))){
        fprintf(stderr,"NXCHECK mismatch seq=%d it=%d D=%d x=%d\n",ns_seq,it,
            !!memcmp(nx_d(),nx_in.D,sizeof(nx_in.D)),!!memcmp(c->CKTrhs+1,nx_in.x,sizeof(nx_in.x)));
        _exit(107);
    }
    if(nx_in.flags&NS_FINAL){
        int old=memcmp(c->CKTrhsOld+1,nx_shadow_end.oldx,sizeof(nx_shadow_end.oldx))!=0;
        int bad=nx_assert_solve(c->CKTmatrix->SMPkluMatrix,nx_shadow_end.raw);
        int cap=0;
        if(h2tran)for(int j=0;j<3;j++){
            if(memcmp(c->CKTstate0+nx_cap_index[j],nx_shadow_end.caps+2*j,2*sizeof(double)))cap++;
        }
        if(old||bad||cap||c->CKTnoncon){
            fprintf(stderr,"NXEND mismatch tran=%d seq=%d it=%d old=%d axb=%d caps=%d noncon=%d\n",
                h2tran,ns_seq,it,old,bad,cap,c->CKTnoncon);
            _exit(107);
        }
    }
    nx_pending=0;nx_proof_count++;
}
/* Estimate only when to check the ticket. The GPU still decides how many
   rounds it can execute and the CPU observes the same acquire/release word.
   Use a low envelope of measured per-round response times, since a client
   that was descheduled should not teach subsequent clients to wait longer.
   Transient predictions can end early, so lead by at most two rounds. */
static unsigned nx_first_sleep(int n){
    if(!nx_poll||!(nx_nap&(h2tran?2:1)))return 0;
    double unit=h2tran?nx_tr_ns:nx_dc_ns;
    if(!unit)unit=nx_dc_ns;
    if(!unit)return 0;
    int span=h2tran?(n>2?2:n):n;
    double lead=unit*(double)span*((nx_nap&4)?.94:.72);
    if(lead>6000000.)lead=6000000.;
    return lead>nx_poll*1000.? (unsigned)lead:0;
}
static void nx_observe_wait(uint64_t elapsed,int completed){
    if(!nx_nap||completed<2||(!h2tran&&completed<16))return;
    double sample=(double)elapsed/completed;
    if(sample<10000.||sample>300000.)return;
    double *estimate=h2tran?&nx_tr_ns:&nx_dc_ns;
    if(!*estimate||sample<*estimate)*estimate=sample;
    else *estimate+=.02*(sample-*estimate);
}
/* Previous contents are eligible only after a successful response, and
   only with the exact generation, case and slot. A step retry may keep
   the same state, while acceptance can shift history by one position. */
static uint64_t nx_encode_history(NxSlot *s,const double *src){
    uint64_t same=0,rot=0;
    memset(s->mask,0,sizeof s->mask);
    for(int t=0;t<NP/H2T;t++){
        const double *a=src+(t*H2IN+H2M)*H2T;
        const double *b=s->data.D+(t*H2IN+H2M)*H2T;
        for(int f=0;f<H2IN-H2M;f++){
            const double *field=a+f*H2T,*prev=b+f*H2T;
            if(!memcmp(field,prev,H2T*sizeof(double))){
                s->mask[t][0][f/32]|=1u<<(f%32);same+=H2T*sizeof(double);
            }else if(f>=H2S&&f<3*H2S&&!memcmp(field,prev-H2S*H2T,H2T*sizeof(double))){
                s->mask[t][1][f/32]|=1u<<(f%32);rot+=H2T*sizeof(double);
            }
        }
    }
    nx_exact_same+=same;nx_exact_rot+=rot;nx_exact_masks+=sizeof s->mask;
    return same+rot;
}
static int nx_dispatch(CKTcircuit *c,int it,int n){
    /* A shared DC anchor is on the dependency path of up to 99 clients.
       It can rejoin the transient queue immediately after publication. */
    if(!h2tran&&nb_cpu_anchor())return 0;
    if(!ns_gpu||nx_slow||ns_gpu>3||ns_policy==1||ns_policy==2||ns_policy==3||
       ns_policy==5||ns_policy==6||ns_policy==8||ns_policy>=11)return 0;
    const uint64_t start=nx_clock();
    if(!nx_ch){
        if(!nx_connect())_exit(108);
        nx_setup_ns=nx_clock()-start;
    }
    nx_try++;
    if(ns_gpu==3&&nx_home!=2&&!nx_was_pred&&!nx_profitable(n,it)){nx_tail++;return 0;}
    int id=nx_select(n);
    if(id<0){nx_dropped++;return 0;}
    NxSlot *slot=nx_ch->slot+id;
    int dev=slot->card;
    NxCard *m=nx_ch->gpu+dev;
    nx_crossed+=nx_numa>=0&&m->numa>=0&&nx_numa!=m->numa;
    int num=__atomic_add_fetch(&m->active,1,__ATOMIC_RELAXED);
    if(ns_gpu!=1&&num>nx_limit){
        __atomic_sub_fetch(&m->active,1,__ATOMIC_RELAXED);
        __atomic_store_n(&slot->owner,0,__ATOMIC_RELEASE);nx_dropped++;return 0;
    }
    __atomic_add_fetch(&m->reserved,n,__ATOMIC_RELAXED);
    __atomic_add_fetch(&m->launched,1,__ATOMIC_RELAXED);
    nx_change+=nx_prev>=0&&nx_prev%nx_ch->cards!=dev;nx_prev=id;
    nx_used|=1<<dev;
    uint64_t bytes=sizeof(NsState);
    int same_state=slot->key==nx_key&&slot->completed&&slot->status==0;
    if(slot->key!=nx_key){
        slot->key=nx_key;memcpy(&slot->device,&nx_layout,sizeof(nx_layout));bytes+=sizeof(nx_layout);
    }
    slot->prefer=nx_transport&2;
    if((nx_transport&1)&&same_state){
        /* A successful cached slot echoes the complete state of its CTA.
           Check the three Y vectors against the incoming packed input by
           exact bytes. A rejected solve or a changed key forces full input. */
        const double *src=nx_was_pred&&nx_staged==2?nx_in.D:nx_d();
        int equal=1;
        nx_repeat++;
        for(int b=0;b<NP;b+=H2T)if(memcmp(src+b*H2IN,slot->data.D+b*H2IN,H2T*H2M*sizeof(double))){equal=0;break;}
        if(equal){
            slot->prefer|=1;nx_retain++;
            nx_elided_in+=NP*H2M*sizeof(double);bytes-=NP*H2M*sizeof(double);
            if(nx_transport&4){
                slot->prefer|=4;
                uint64_t fewer=nx_encode_history(slot,src);
                bytes+=sizeof slot->mask;bytes-=fewer;nx_elided_in+=fewer;
            }
        }
    }
    nx_input(c,it,n,&slot->data,(nx_transport&8)&&(slot->prefer&1));
    int seq=++slot->seq;
    nx_sent++;
    if(h2tran)nx_trsent++;
    else if(ns_kind==1)nx_direct_submit++;
    if(ns_gpu>=3)nx_phase(h2tran?5:2);
    int relay=nx_wake&1;
    if(nx_wake&4){
        /* Local decisions depend only on admitted work. If there are
           many simultaneous wakeups, let timers pace this request. */
        int queued=0;
        for(int g=0;g<nx_ch->cards;g++)queued+=__atomic_load_n(&nx_ch->gpu[g].active,__ATOMIC_RELAXED);
        if(queued>nx_pressure_wait)nx_pressure_wait=queued;
        int threshold=nx_wake==4?(nx_last_wake?155:114):(nx_last_wake?236:192);
        relay=h2tran&&queued<=threshold;
        nx_wake_events+=relay!=nx_last_wake;nx_last_wake=relay;
    }
    if(relay){nx_wake_issued++;__atomic_store_n(&slot->requested,seq,__ATOMIC_RELEASE);}
    __atomic_store_n(&slot->ask,seq,__ATOMIC_RELEASE);
    int waits=0;
    unsigned lead=nx_nap?nx_first_sleep(n):0;
    while(__atomic_load_n(&slot->done,__ATOMIC_ACQUIRE)!=seq){
        if(relay){
            /* Completion may race either the initial read or the syscall.
               The kernel compares the exact word when parking this task. */
            int prior=__atomic_load_n(&slot->done,__ATOMIC_ACQUIRE);
            if(prior==seq)break;
            struct timespec ts={0,2000000L};
            int a=syscall(SYS_futex,&slot->done,FUTEX_WAIT,prior,&ts,NULL,0);
            if(a==0)nx_futexhit++;
            else if(errno==ETIMEDOUT)nx_futextime++;
            else if(errno!=EINTR&&errno!=EAGAIN)_exit(109);
        }else if(nx_poll){
            long ns=nx_poll*1000;
            if(waits==0&&lead){ns=lead;nx_sleep_leads++;nx_lead_time+=lead;}
            struct timespec ts={0,ns};nanosleep(&ts,NULL);
        }else __asm__ __volatile__("pause");
        if(++waits%(nx_poll||nx_wake?16:32768)==0&&nx_clock()-start>4000000000ull){
            nx_slow=1;nx_fallback++;
            fprintf(stderr,"NX_TIMEOUT card=%d seq=%d\n",dev,seq);
            return 0;
        }
    }
    if(relay)__atomic_store_n(&slot->requested,0,__ATOMIC_RELEASE);
    int rc=slot->status,cnt=slot->completed,steps=slot->executed;
    nx_sleep_calls+=waits;
    nx_wake_early+=waits>1;
    int fin=!rc&&!!(slot->data.flags&NS_FINAL);
    int cut=!rc&&!!(slot->data.flags&NS_CUT);
    int passed=!rc&&cnt>0&&cnt<=n&&(cnt==n||fin||cut);
    if(ns_gpu>=3)nx_phase(h2tran?3:1);
    if(!rc&&!passed)_exit(108);
    nx_pick+=steps;nx_cache+=slot->cache;
    for(int q=0;q<5;q++)nx_ticks[q]+=slot->cycles[q];
    if(passed){
        if(fin){
            bytes+=sizeof(NsFinish);
            if(h2tran)nx_finaltr++;else nx_lastdc++;
        }
        nx_cutcount+=cut;
        if(nx_shadow){
            memcpy(&nx_in,&slot->data,sizeof(nx_in));nx_pending=it+cnt;
            if(fin)memcpy(&nx_shadow_end,&slot->proof,sizeof(nx_shadow_end));
        }else{
            nx_save(c,&slot->data,cnt-nx_was_pred);nx_done+=cnt;
            if(nx_was_pred)c->CKTmode=257;
            if(h2tran)nx_trdone+=cnt;else if(ns_kind==1)nx_direct_work+=cnt;
            if(fin)nx_finish(c,&slot->data,&slot->proof);
        }
        bytes+=sizeof(NsState);nx_accept++;
        if(slot->prefer&2){
            if(slot->saved<0||slot->saved>(int)sizeof(slot->data.D))_exit(108);
            nx_elided_out+=slot->saved;bytes-=slot->saved;
        }
        __atomic_add_fetch(&m->rounds,nx_shadow?0:cnt,__ATOMIC_RELAXED);
    }else{
        nx_fallback++;nx_errors+=!!(rc&~8);nx_stops+=!!(rc&8);
        if(rc&~8)fprintf(stderr,"NXREJECT status=%d transient=%d it=%d requested=%d executed=%d completed=%d case=%d\n",
                          rc,h2tran,it,n,steps,cnt,ns_ix+1);
        __atomic_add_fetch(&m->rejected,1,__ATOMIC_RELAXED);
    }
    uint64_t diff=nx_clock()-start;
    if(nx_nap&&passed){nx_observe_wait(diff,cnt);nx_busy_time+=diff;}
    if(h2tran){
        nx_trns+=diff;nx_trexec+=steps;nx_tracc+=passed;
        nx_trfail+=!passed;nx_trstop+=!!(rc&8);
    }
    if(steps>12&&diff<300000ull*(uint64_t)steps){
        __atomic_add_fetch(&m->duration,diff,__ATOMIC_RELAXED);
        __atomic_add_fetch(&m->completed,steps,__ATOMIC_RELAXED);
    }
    nx_ns+=diff;nx_bytes+=bytes;
    if(diff>nx_max_ns)nx_max_ns=diff;
    __atomic_add_fetch(&m->transfers,bytes,__ATOMIC_RELAXED);
    __atomic_add_fetch(&m->wait,diff,__ATOMIC_RELAXED);
    __atomic_sub_fetch(&m->reserved,n,__ATOMIC_RELAXED);
    __atomic_sub_fetch(&m->active,1,__ATOMIC_RELAXED);
    __atomic_store_n(&slot->owner,0,__ATOMIC_RELEASE);
    if(ns_trace)fprintf(stderr,"NXREQ row=%d seq=%d it=%d device=%d n=%d rc=%d exec=%d ns=%llu\n",
        ns_ix+1,ns_seq,it,dev,n,rc,steps,(unsigned long long)diff);
    return passed&&!nx_shadow?cnt:0;
}
static void nx_report_gpu(void){
    if(nx_pending)_exit(107);
    if(!ns_gpu)return;
    if(ns_gpu>=3)nx_phase(4);
    if(nx_wake)fprintf(stderr,"NXEXT wake=%d signals=%d slow_wake=%d relay_jobs=%d relay_flips=%d relay_peak=%d\n",
           nx_wake,nx_futexhit,nx_futextime,nx_wake_issued,nx_wake_events,nx_pressure_wait);
    fprintf(stderr,"NXEXT nap=%d home=%d pauses=%d repeated=%d leads=%d lead_ns=%llu wall_accepted=%llu dc_unit=%.3f tr_unit=%.3f\n",
        nx_nap,nx_home,nx_sleep_calls,nx_wake_early,nx_sleep_leads,(unsigned long long)nx_lead_time,
        (unsigned long long)nx_busy_time,nx_dc_ns,nx_tr_ns);
    if(nx_min_load)fprintf(stderr,"NXEXT fleet=%d load_peak=%d tr_on=%d tr_off=%d tr_cpu=%d tr_batch=%d\n",
        nx_min_load,nx_pressure,nx_on,nx_off,nx_cpu_steps,nx_batch_steps);
    if(nx_transport&4)fprintf(stderr,"NXEXT same_row=%llu rotated=%llu meta_bytes=%llu\n",
        (unsigned long long)nx_exact_same,(unsigned long long)nx_exact_rot,(unsigned long long)nx_exact_masks);
    if(nx_transport)fprintf(stderr,"NXEXT patch=%d candidates=%d reuse_y=%d less_in=%llu less_out=%llu\n",
        nx_transport,nx_repeat,nx_retain,(unsigned long long)nx_elided_in,(unsigned long long)nx_elided_out);
    fprintf(stderr,"NXEXT chosen_tr=%d live_dc=%d live_tr=%d\n",nx_transchoice,nx_load_tr,nx_live_tr);
    fprintf(stderr,"NXEXT cut_count=%d final_dc=%d final_tr=%d final_checks=%d final_reject=%d\n",
        nx_cutcount,nx_lastdc,nx_finaltr,nx_final_checks,nx_final_rejects);
    if(ns_tr)fprintf(stderr,"NXEXT tr_sent=%d tr_accept=%d tr_gpu=%d tr_exec=%d tr_stop=%d tr_rollback=%d tr_wait=%llu\n",
        nx_trsent,nx_tracc,nx_trdone,nx_trexec,nx_trstop,nx_trfail,(unsigned long long)nx_trns);
    fprintf(stderr,"NXEXT cpu_tail=%d direct_steps=%d direct_sent=%d remote=%d\n",nx_tail,nx_direct_work,nx_direct_submit,nx_crossed);
    fprintf(stderr,"HYBRID tried=%d drop=%d sent=%d accept=%d gpu=%d exec=%d rollback=%d stop=%d error=%d proof=%d mask=%d move=%d hit=%d elapsed=%llu maxwait=%llu connect=%llu bytes=%llu model=%llu stamp=%llu lu=%llu conv=%llu device=%llu timeout=%d\n",
        nx_try,nx_dropped,nx_sent,nx_accept,nx_done,nx_pick,nx_fallback,nx_stops,nx_errors,nx_proof_count,nx_used,nx_change,nx_cache,
        (unsigned long long)nx_ns,(unsigned long long)nx_max_ns,(unsigned long long)nx_setup_ns,(unsigned long long)nx_bytes,
        (unsigned long long)nx_ticks[0],(unsigned long long)nx_ticks[1],(unsigned long long)nx_ticks[2],
        (unsigned long long)nx_ticks[3],(unsigned long long)nx_ticks[4],nx_slow);
}
/* In predictor mode intercept the already packed model inputs. All source
   devices still execute inside the stock CKTload, including pulse breakpoints.
   No state is committed until the device returns a valid response. */
static int nx_stage_predictor(CKTcircuit *c,const H2Mos *h,const double *v){
    if(!nx_can_pred||nx_slow||!h2tran||c->CKTmode!=0x2001||h->CKTmode!=0x2001||
       h->version||h->bad||nx_active||nx_pending||h->count!=NM||h->padded!=NP||
       !nx_ch||nx_layout.idx!=ns_ix||!nx_capture_caps(c))return 0;
    nx_can_pred=0;
    if(nx_shadow){
        memcpy(nx_in.D,v,sizeof(nx_in.D));nx_staged=2;
        return 0;
    }
    nx_staged=1;
    return 1;
}
int nx_predictor(CKTcircuit *c,int budget){
    if(!nx_staged)return 0;
    nx_predcount++;nx_was_pred=1;nx_attempt=ns_seq;
    int n=nx_span<budget-1?nx_span:budget-1;
    int used=n>=2?nx_dispatch(c,0,n):0;
    nx_was_pred=0;
    int skipped=nx_staged==1;
    nx_staged=0;
    if(used||nx_pending)nx_predok++;
    if(skipped&&!used){nx_predretry++;return -1;}
    return used;
}
