"""Bound the head start of newer arrivals over a suspended job.
Release comparisons use already admitted work and the current ready head only.
The rolling service estimate uses only finished, non-cloned computations.
"""
from pathlib import Path as P
import sys
def patch(path):
    s=path.read_text()
    def edit(a,b):
        nonlocal s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    edit('static int live_before(const LiveJob *a,const LiveJob *b){','''static const uint64_t *admission;
static int live_before(const LiveJob *a,const LiveJob *b){''')
    edit('    if(!b)return 1;','''    if(!b)return 1;
    if(admission&&admission[a->row]!=admission[b->row])
        return admission[a->row]<admission[b->row];''')
    edit('    int merge=getoption_f','''    int pace=getoption_f("H2_PACE",0),early=0,budget=0;
    uint64_t cost=0;
    int completed_cost=0;
    fc(0<=pace&&pace<=4,"age policy");
    if(pace)admission=release;
    int merge=getoption_f''')
    edit('            if(!r&&head<group_count&&release[schedule[head]]<=now){','''            if(!r&&pace&&held&&head<group_count&&release[schedule[head]]<=now){
                LiveJob *u=NULL;
                for(int i=0;i<n;i++)if(jobs[i].paused&&live_before(jobs+i,u))u=jobs+i;
                fc(u!=NULL,"old work");
                uint64_t age=now-u->ready;
                uint64_t avg=completed_cost?cost/completed_cost:u->used;
                uint64_t newer=release[schedule[head]],prev=release[u->row];
                /* Compare actual service, work already received and time
                   spent in suspension. Simultaneous arrivals have equal age. */
                uint64_t credit=avg>u->used?avg-u->used:avg/4;
                int due=(pace==1 && newer>prev) ||
                        (pace==2 && (age>=credit || held>=cpus)) ||
                        (pace==3 && (newer>prev || age>=credit || held>=cpus/2)) ||
                        (pace==4 && newer>prev && (age>=credit/2 || held>=cpus/2));
                if(due){r=u;early++;if(held>=cpus)budget++;}
            }
            if(!r&&head<group_count&&release[schedule[head]]<=now){''')
    edit('        done++;r->retry=0;', '''        if(!r->retry&&group_size[id]<2){cost+=r->used;completed_cost++;}
        done++;r->retry=0;''')
    edit(' pairs=%d spent_ns=',' pairs=%d early=%d pressure=%d spent_ns=')
    edit('highest,total_stops,joins,','highest,total_stops,joins,early,budget,')
    path.write_text(s)
if __name__=='__main__':patch(P(sys.argv[1]))
