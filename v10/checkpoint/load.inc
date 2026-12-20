/* Isolated, identical-parameter checkpoint at the first accepted DC point.
 * No transient data exist at this point. Each member computes its own whole
 * trajectory and runs the residual check independently. Only the designated
 * lane is active while its parent waits. Unsupported cases run from cold. */
typedef struct{int complete,attempt;uint64_t start,stop;} HHChild;
static HHChild *hh_children;
static int group_mode,group_stripe,group_lane[100],group_count,group_owner[100],group_size[100],group_next[100];
static int group_case,group_slot,group_done,group_ready;
static int same_exact(int a,int b){
    return !memcmp(rowdata[a],rowdata[b],sizeof(rowdata[0]));
}
static void group_plan(int n,int lanes){
    group_mode=getoption_f("H2_GROUP",0);
    group_stripe=getoption_f("H2_STRIPE",0);
    group_count=n;
    for(int i=0;i<100;i++){group_lane[i]=i;group_next[i]=-1;group_owner[i]=i;}
    if(!group_mode)return;
    fc(group_mode>=1&&group_mode<=3&&!group_stripe,"snapshot policy");
    fc(!getenv("H2_PREDICT")&&!getenv("H2_TRANSFER")&&!getenv("H2_FACTOR_CACHE")&&!getenv("H2_BRANCH")
       &&getoption_f("H2_EXACT",0)==1&&getoption_f("H2_VERIFY",0)==3,"strict independent DC only");
    int tail[100],order[100],number=0;
    for(int j=0;j<n;j++){
        int a=schedule[j],p=a;
        for(int k=0;k<j;k++){
            int b=schedule[k];
            if(group_owner[b]!=b||group_size[b]>=3)continue;
            if(same_exact(a,b)){p=b;break;}
        }
        if(p!=a)group_next[tail[p]]=a;
        tail[p]=a;group_owner[a]=p;group_size[p]++;
    }
    for(int count=3;count;--count){
        for(int i=0;i<n;i++){
            int id=schedule[i];
            if(group_size[id]==count){
                order[number++]=id;
                if(group_mode==1)for(int k=group_next[id];k>=0;k=group_next[k])order[number++]=k;
            }
        }
    }
    group_count=number;
    fc(group_count>0&&group_count<=n,"checkpoint groups");
    memcpy(schedule,order,number*sizeof(int));
    if(group_mode==3){
        hh_children=mmap(NULL,sizeof(HHChild)*n,PROT_READ|PROT_WRITE,MAP_ANONYMOUS|MAP_SHARED,-1,0);
        fc(hh_children!=MAP_FAILED,"checkpoint metadata");
    }
}
static int group_redirect(int row){
    /* Only the raw header is present, before the first call to CKTdump. */
    extern FILE *rawfileFp;
    if(!rawfileFp)return 0;
    char old[80],name[80],buf[4096];
    snprintf(old,sizeof(old),"test_%03d.raw",group_case+1);
    snprintf(name,sizeof(name),"test_%03d.raw",row+1);
    int in=open(old,O_RDONLY);
    int out=open(name,O_WRONLY|O_CREAT|O_EXCL,0600);
    if(in<0||out<0)return 0;
    off_t pos=ftello(rawfileFp);struct stat a,b;
    if(fstat(in,&a)||fstat(fileno(rawfileFp),&b)||a.st_ino!=b.st_ino||a.st_dev!=b.st_dev
       ||pos<0||pos>65536||a.st_size!=pos)return 0;
    off_t total=0;
    while(total<pos){
        ssize_t got=read(in,buf,sizeof(buf));
        if(got<=0||write(out,buf,got)!=got)return 0;
        total+=got;
    }
    if(dup2(out,fileno(rawfileFp))<0||fseeko(rawfileFp,pos,SEEK_SET))return 0;
    close(in);close(out);
    static char filename[80];
    snprintf(filename,sizeof(filename),"%s",name);ft_rawfile=filename;
    return 1;
}
void hh_checkpoint(void){
    if(!group_ready||group_done)return;
    group_done=1;
    int count=0;
    for(int j=group_next[group_case];j>=0;j=group_next[j]){
        if(!same_exact(group_case,j))continue;
        if(fflush(NULL))continue;
        HHChild *a=hh_children+j;a->start=mono_f();
        pid_t p=fork();
        if(p<0)continue;
        if(!p){
            char log[80];snprintf(log,sizeof(log),"test_%03d.log",j+1);
            if(!freopen(log,"wb",stdout)||dup2(STDOUT_FILENO,STDERR_FILENO)<0)_exit(92);
            fprintf(stderr,"CASEPACK row=%d slot=%d recovery=0 share_clone=1 share_parent=%d\n",j+1,group_slot,group_case+1);
            if(!same_exact(group_case,j)||!group_redirect(j))_exit(92);
            return;
        }
        int status;pid_t child;
        do{child=waitpid(p,&status,0);}while(child<0&&errno==EINTR);
        a->stop=mono_f();a->attempt=1;
        if(child==p&&WIFEXITED(status)&&!WEXITSTATUS(status)){
            a->complete=1;count++;
        }else{
            char source[80],failed[80];
            snprintf(source,sizeof(source),"test_%03d.log",j+1);
            snprintf(failed,sizeof(failed),"test_%03d.snapshot.log",j+1);
            if(rename(source,failed)&&errno!=ENOENT)fc(0,"failed checkpoint log");
        }
    }
    fprintf(stderr,"CASEPACK share_emitted=%d\n",count);
}
