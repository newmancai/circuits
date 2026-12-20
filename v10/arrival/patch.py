"""Add a monotonic release gate to the already generated checkpoint client.
All rows are in the deck. This is a synthetic availability timetable, with
no case-specific pre-execution, no reordering and no snapshot of future rows."""
from pathlib import Path as P
import sys
p=P(sys.argv[1])
s=p.read_text()
def edit(a,b):
 global s
 if s.count(a)!=1:raise RuntimeError((a,s.count(a)))
 s=s.replace(a,b)
a='    group_plan(n,cpus);'
edit(a,a+'''
    fc(!group_mode&&!arr&&!getenv("H2_FACTOR_CACHE")&&!getenv("H2_BRANCH"),"future row reuse");
    uint64_t release[100]={0};
    const char *base=getenv("H2_BASE_NS");
    fc(base&&!getenv("H2_PREDICT")&&!getenv("H2_TRANSFER"),"release epoch");
    uint64_t epoch=strtoull(base,NULL,10);
    fc(epoch>0&&epoch<=mono_f(),"monotonic clock");
    FILE *tab=fopen("release.ns","r");
    fc(tab!=NULL,"release schedule");
    for(int i=0;i<n;i++){
        unsigned long long offset;
        fc(fscanf(tab,"%llu",&offset)==1&&offset<=10000000000ULL,"release offset");
        release[i]=epoch+offset;
        fc(!i||release[i]>=release[i-1],"release order");
    }
    fclose(tab);''')
a='    while(done<n){'
edit(a,a+'''
        uint64_t wake=UINT64_MAX;''')
a='                int next;'
edit(a,'''                int pos=group_stripe?group_lane[i]:head;
                if(pos<group_count&&release[schedule[pos]]>mono_f()){
                    uint64_t when=release[schedule[pos]];
                    if(when<wake)wake=when;
                    continue;
                }
'''+a)
edit('        do{child=waitpid(-1,&status,0);}while(child<0&&errno==EINTR);','''        do{child=waitpid(-1,&status,wake==UINT64_MAX?0:WNOHANG);}while(child<0&&errno==EINTR);
        if(wake!=UINT64_MAX&&(child==0||(child<0&&errno==ECHILD))){
            /* Block until the next release if no work remains in flight.
             * Otherwise poll for completions at a bounded interval. */
            uint64_t now=mono_f();
            if(child==0&&wake>now+50000ULL)wake=now+50000ULL;
            struct timespec ts={.tv_sec=wake/1000000000ULL,.tv_nsec=wake%1000000000ULL};
            if(wake>now){
                int error;
                do{error=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&ts,NULL);}while(error==EINTR);
                fc(!error,"sleep");
            }
            continue;
        }''')
p.write_text(s)
