/* Stage boundary immediately after a fully accepted solution. Each job
 * retains its whole process image. A stopped child has no runnable threads.
 * Only children of this scheduler are signaled, with pid reuse excluded by
 * waitpid. Snapshot groups are kept indivisible until their members exit. */
#include <sys/prctl.h>
typedef struct {
    int finish,stage[100];uint64_t elapsed[100];
} LiveBatch;
typedef struct {
    pid_t pid;
    int row,slot,paused,retry;
    uint64_t start,first,ready,resumed,used;
} LiveJob;
static LiveBatch *live_board;
static int live_stride,live_window,live_order,live_enabled,live_row,live_count,live_paused;
static uint64_t live_wait,live_time;
static void live_log(void){
    fprintf(stderr,"CASEPACK schedule_cuts=%d schedule_wait_us=%.4f schedule_points=%d\n",live_paused,live_wait*1.e-3,live_count);
}
void stages_point(void){
    if(!live_enabled)return;
    int point=live_count++;
    if(__atomic_load_n(&live_board->finish,__ATOMIC_ACQUIRE))return;
    if(point){
        if(!live_stride)return;
        if(live_stride>0&&point%live_stride)return;
        if(live_stride<0&&mono_f()-live_time<(uint64_t)(-live_stride)*1000)return;
    }
    live_paused++;
    __atomic_store_n(&live_board->stage[live_row],point+1,__ATOMIC_RELEASE);
    uint64_t t=mono_f();
    if(raise(SIGSTOP))_exit(118);
    live_time=mono_f();live_wait+=live_time-t;
}
static int live_before(const LiveJob *a,const LiveJob *b){
    if(!b)return 1;
    int left=__atomic_load_n(&live_board->stage[a->row],__ATOMIC_ACQUIRE);
    int right=__atomic_load_n(&live_board->stage[b->row],__ATOMIC_ACQUIRE);
    /* Lowest accepted-point count first, then FIFO. No cost oracle. */
    if(live_order==1&&a->used!=b->used)return a->used<b->used;
    if(live_order==2&&a->used!=b->used)return a->used>b->used;
    if(live_order!=3&&left!=right)return left<right;
    return a->ready<b->ready;
}
static void live_run(int n,int cpus){
    fc((!group_mode||group_mode==3)&&!group_stripe&&!getenv("H2_SCHEDULE"),"stage scheduling flags");
    fc(!getenv("H2_PREDICT")&&!getenv("H2_TRANSFER")&&!getenv("H2_FACTOR_CACHE")&&!getenv("H2_BRANCH")
       &&getoption_f("H2_EXACT",0)==1&&getoption_f("H2_VERIFY",0)==3,"stage safety");
    live_stride=getoption_f("H2_STRIDE",0);
    live_window=getoption_f("H2_WINDOW",n);
    live_order=getoption_f("H2_ORDER",0);
    fc(live_window>=0&&live_window<=n&&live_stride>=-100000&&live_stride<=10000&&live_order>=0&&live_order<=3,"schedule parameters");
    live_board=mmap(NULL,sizeof(LiveBatch),PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    fc(live_board!=MAP_FAILED,"cohort board");
    LiveJob jobs[100]={0};
    int head=0,done=0,active=0,held=0,peak=0,total_stops=0,highest=0;
    int slot[100]={0};
    uint64_t first=mono_f(),begin=first,area=0;
    pid_t leader=getpid();
    while(done<n){
        if(held+active+group_count-head<=cpus)__atomic_store_n(&live_board->finish,1,__ATOMIC_RELEASE);
        while(active<cpus){
            LiveJob *r=NULL;
            for(int i=0;i<n;i++)if(jobs[i].retry&&!jobs[i].pid){r=jobs+i;break;}
            if(!r&&head<group_count){
                int ix=schedule[head++];r=jobs+ix;r->row=ix;r->start=mono_f();
                fc(!r->pid,"duplicate process");
            }
            if(!r&&held){
                for(int i=0;i<n;i++)if(jobs[i].paused&&live_before(jobs+i,r))r=jobs+i;
                fc(r!=NULL,"missing continuation");
            }
            if(!r)break;
            int where=0;
            while(where<cpus&&slot[where])where++;
            fc(where<cpus,"active budget");slot[where]=1;
            uint64_t t=mono_f();
            area+=(t-begin)*active;begin=t;
            r->slot=where;r->resumed=t;
            if(r->paused){
                fc(r->pid>0&&kill(r->pid,SIGCONT)==0,"resume child");
                r->paused=0;held--;
            }else{
                pid_t id=fork();fc(id>=0,"stage launch");
                if(!id){
                    if(prctl(PR_SET_PDEATHSIG,SIGKILL)||getppid()!=leader)_exit(118);
                    live_row=r->row;live_time=mono_f();
                    live_enabled=!r->retry&&(group_count-head<live_window)&&group_size[live_row]<2;
                    if(atexit(live_log))_exit(118);
                    launch_f(r->row,r->retry,where);return;
                }
                r->pid=id;
            }
            active++;
            if(active>peak)peak=active;
            if(active+held>highest)highest=active+held;
        }
        fc(active>0&&active<=cpus,"empty runnable set");
        int status;pid_t who;
        do{who=waitpid(-1,&status,WUNTRACED);}while(who<0&&errno==EINTR);
        fc(who>0,"child event");
        uint64_t t=mono_f();
        int id=0;while(id<n&&jobs[id].pid!=who)id++;
        fc(id<n&&!jobs[id].paused,"unknown child");
        LiveJob *r=jobs+id;
        area+=(t-begin)*active;begin=t;
        r->used+=t-r->resumed;
        slot[r->slot]=0;active--;
        if(WIFSTOPPED(status)){
            fc(WSTOPSIG(status)==SIGSTOP,"unexpected stop");
            r->ready=t;r->paused=1;held++;total_stops++;continue;
        }
        r->pid=0;
        int rc=WIFEXITED(status)?WEXITSTATUS(status):254;
        if((rc==1||rc==97)&&!r->retry){
            r->retry=1;r->first=t;
            char weak[80],bad[80];snprintf(weak,sizeof weak,"test_%03d.log",id+1);
            snprintf(bad,sizeof bad,"test_%03d.failed.log",id+1);
            fc(!rename(weak,bad),"failed log");continue;
        }
        dprintf(STDOUT_FILENO,"FCASE %d %d %d %d %llu %llu %llu\n",id+1,r->slot,rc,r->retry,
            (unsigned long long)r->start,(unsigned long long)t,(unsigned long long)r->first);
        fc(!rc,"simulation error");
        done++;r->retry=0;
        if(group_mode==3&&group_owner[id]==id){
            for(int j=group_next[id];j>=0;j=group_next[j]){
                HHChild *info=hh_children+j;
                if(info->complete){
                    dprintf(STDOUT_FILENO,"FCASE %d %d 0 0 %llu %llu 0\n",j+1,r->slot,
                        (unsigned long long)info->start,(unsigned long long)info->stop);
                    done++;
                }else{
                    fc(group_count<n,"unavailable checkpoint");
                    schedule[group_count++]=j;
                }
            }
        }
    }
    fc(!active&&!held&&done==n,"stage shutdown");
    dprintf(STDOUT_FILENO,"SCHEDULE rows=%d peak=%d alive=%d cuts=%d spent_ns=%llu interval_ns=%llu\n",done,peak,highest,total_stops,
            (unsigned long long)area,(unsigned long long)(begin-first));
    _exit(0);
}
