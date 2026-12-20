"""Inject a new batch dispatcher only into an explicitly selected build."""
from pathlib import Path as P
def prepare(master):
 def edit(a,b):
  nonlocal master
  assert master.count(a)==1,a
  master=master.replace(a,b)
 a='extern char *ft_rawfile;'
 edit(a,a+'\n'+P('checkpoint/load.inc').read_text())
 a='    apply_f(ix,0);'
 edit(a,a+'''
    group_case=ix;group_slot=slot;
    group_ready=group_mode==3&&!retry&&group_size[ix]>1;
    if(hh_children&&hh_children[ix].attempt)
        fprintf(stderr,"CASEPACK share_cold=1 share_wasted_us=%.5f\\n",(hh_children[ix].stop-hh_children[ix].start)*1e-3);''')
 a='    signal(SIGCHLD,SIG_DFL);'
 edit(a,a+'''
    group_plan(n,cpus);
    int local[100];
    for(int i=0;i<100;i++)local[i]=-1;''')
 edit('''        for(int i=0;i<cpus;i++)if(!a[i].pid&&(head<n||a[i].retry)){
            if(!a[i].retry){a[i].ix=schedule[head++];a[i].start=mono_f();a[i].first=0;}''',
 '''        for(int i=0;i<cpus;i++)if(!a[i].pid){
            if(!a[i].retry){
                int next;
                if(local[i]>=0){
                    next=local[i];local[i]=-1;
                }else if(group_stripe){
                    if(group_lane[i]>=group_count)continue;
                    next=schedule[group_lane[i]];group_lane[i]+=cpus;
                }else{
                    if(head>=group_count)continue;
                    next=schedule[head++];
                }
                a[i].ix=next;a[i].start=mono_f();a[i].first=0;
            }''')
 a='        r->retry=0;done++;'
 edit(a,a+'''
        if(group_mode==2){
            local[id]=group_next[r->ix];
        }else if(group_mode==3&&group_owner[r->ix]==r->ix){
            for(int j=group_next[r->ix];j>=0;j=group_next[j]){
                HHChild *info=hh_children+j;
                if(info->complete){
                    dprintf(STDOUT_FILENO,"FCASE %d %d 0 0 %llu %llu 0\\n",j+1,id,
                        (unsigned long long)info->start,(unsigned long long)info->stop);
                    done++;
                }else{
                    fc(group_count<n,"cold launch capacity");
                    schedule[group_count++]=j;
                }
            }
        }''')
 return master
