"""Attach release gates to the strict CPU engine. A group may only grow from
cases already released at the instant the owner is dispatched. A waiting
continuation resumes immediately if there is no eligible new case."""
from pathlib import Path as P
import sys,subprocess as sp
def patch(p):
    code=p.read_text();gate=P('stages/gate.inc').read_text()
    assert code.count(gate)==1
    p.write_text(code.replace(gate,'/* CPU_RELEASE_GATE */'))
    sp.run([sys.executable,'-B','arrival/patch.py',str(p)],check=True)
    s=p.read_text()
    def edit(a,b):
        nonlocal s
        if s.count(a)!=1:raise ValueError((a,s.count(a)))
        s=s.replace(a,b)
    edit('    if(getoption_f("H2_STAGE_FIFO",0)){live_run(n,cpus);return;}', '')
    edit('    fclose(tab);', '''    fclose(tab);
    if(getoption_f("H2_STAGE_FIFO",0)){
        live_run(n,cpus,release);
        return;
    }''')
    edit('/* CPU_RELEASE_GATE */',gate)
    edit('static void live_run(int n,int cpus){','static void live_run(int n,int cpus,const uint64_t *release){')
    edit('    int finish,stage[100];','    uint64_t next_release;\n    int finish,stage[100];')
    edit('    if(!live_enabled)return;', '''    if(!live_enabled)return;
    uint64_t when=__atomic_load_n(&live_board->next_release,__ATOMIC_ACQUIRE);
    if(when>mono_f())return;''')
    edit('    uint64_t first=mono_f(),begin=first,area=0;', '''    int merge=getoption_f("H2_READY_JOIN",0),joins=0;
    if(merge){
        group_mode=3;
        hh_children=mmap(NULL,sizeof(HHChild)*n,PROT_READ|PROT_WRITE,MAP_ANONYMOUS|MAP_SHARED,-1,0);
        fc(hh_children!=MAP_FAILED,"checkpoint metadata");
        for(int j=0;j<n;j++)group_size[j]=1;
    }
    uint64_t first=mono_f(),begin=first,area=0;''')
    edit('            if(!r&&head<group_count){','''            uint64_t now=mono_f();
            if(!r&&head<group_count&&release[schedule[head]]<=now){''')
    a='                fc(!r->pid,"duplicate process");'
    edit(a,a+'''
                if(merge && group_owner[ix]==ix) {
                    int last=ix;
                    for(int j=head;j<group_count&&group_size[ix]<3;){
                        int b=schedule[j];
                        if(release[b]>now)break;
                        if(group_owner[b]!=b||!same_exact(ix,b)){j++;continue;}
                        group_owner[b]=ix;group_next[last]=b;last=b;group_size[ix]++;joins++;
                        memmove(schedule+j,schedule+j+1,(size_t)(group_count-j-1)*sizeof(*schedule));
                        group_count--;
                    }
                }''')
    a='            if(!r)break;'
    edit(a,'''            __atomic_store_n(&live_board->next_release,head<group_count?release[schedule[head]]:UINT64_MAX,__ATOMIC_RELEASE);
'''+a)
    a='        fc(active>0&&active<=cpus,"empty runnable set");'
    edit(a,'''        uint64_t wake=active<cpus&&head<group_count?release[schedule[head]]:UINT64_MAX;
        fc(active<=cpus&&(active>0||wake!=UINT64_MAX),"empty runnable set");''')
    edit('        do{who=waitpid(-1,&status,WUNTRACED);}while(who<0&&errno==EINTR);','''        do{who=waitpid(-1,&status,WUNTRACED|(wake!=UINT64_MAX?WNOHANG:0));}while(who<0&&errno==EINTR);
        if(wake!=UINT64_MAX&&(who==0||(who<0&&errno==ECHILD&&!active))){
            uint64_t now=mono_f();
            if(active&&wake>now+50000ULL)wake=now+50000ULL;
            if(wake>now){
                struct timespec ts={.tv_sec=wake/1000000000ULL,.tv_nsec=wake%1000000000ULL};
                int rc;
                do{rc=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&ts,NULL);}while(rc==EINTR);
                fc(rc==0,"clock wait");
            }
            continue;
        }''')
    edit('SCHEDULE rows=%d peak=%d alive=%d cuts=%d spent_ns=%llu interval_ns=%llu','SCHEDULE rows=%d peak=%d alive=%d cuts=%d pairs=%d spent_ns=%llu interval_ns=%llu')
    edit('done,peak,highest,total_stops,','done,peak,highest,total_stops,joins,')
    p.write_text(s)
if __name__=='__main__':patch(P(sys.argv[1]))
