/* The master owns one fully parsed deck but no solved state. The patch
 * updates instance parameters before the native temperature/setup passes.
 * CPU simulations run in separate child processes; no globals are shared. */
#include "ngspice/inpdefs.h"
#include <sys/resource.h>
#include <signal.h>
typedef struct {char name[128];int kind,l,w,m,ext;} Binding;
static double rowdata[100][92];
static int schedule[100];
static Binding ops[49];
static FBind *resolved[49];
static double decimal_input(double v){
    char buf[48],*end=buf;int err=0;
    fc(isfinite(v)&&v>0.,"non-positive");
    /* Match xpressn.c/double_to_string and the active parser library. */
    snprintf(buf,sizeof(buf),"%.15e",v);
    double x=INPevaluate(&end,&err,0);fc(!err&&isfinite(x),"conversion");
    return x;
}
static void read_plan_f(const char *file){
    FILE *f=fopen(file,"rb");fc(!!f,"open");
    int h[4];
    fc(sizeof(Binding)==148&&fread(h,4,4,f)==4&&h[0]==0x4e535047&&h[1]==100&&h[2]==92&&h[3]==49,"header");
    fc(fread(ops,sizeof(Binding),49,f)==49,"operators");
    fc(fread(rowdata,sizeof(rowdata[0]),100,f)==100,"rows");
    fc(fgetc(f)==EOF&&!ferror(f),"size");fclose(f);
    int seen[128]={0};
    for(int i=0;i<49;i++){
        const Binding *b=&ops[i];
        fc(!b->name[127]&&b->l>=0&&b->l<92&&b->kind>=1&&b->kind<=3,"rule");
        if(b->kind==1)fc(b->w>=0&&b->w<92&&b->m>=0&&b->m<92,"field index");
        int k=0;
        while(k<nb&&strcmp(b->name,binds[k].name))k++;
        fc(k<nb&&binds[k].ext==b->ext&&binds[k].kind==b->kind&&!seen[k],"device name or geometry");
        resolved[i]=&binds[k];seen[k]=1;
    }
}
static void apply_f(int ix,int compare){
    const double *r=rowdata[ix];
    int different=0;
    double values[92];
    for(int j=0;j<92;j++)values[j]=decimal_input(r[j]);
    for(int i=0;i<49;i++){
        const Binding *b=&ops[i];FBind *obj=resolved[i];
        int n=1;double dst[9];
        dst[0]=values[b->l];
        if(b->kind==1){
            dst[1]=values[b->w];dst[2]=values[b->m];n=3;
            if(b->ext){
                double w=r[b->w];
                dst[3]=dst[4]=decimal_input((480.*1.e-9)*w);
                dst[5]=dst[6]=decimal_input((960.*1.e-9)+2.*w);
                dst[7]=dst[8]=decimal_input((270.*1.e-9)/w);
                n=9;
            }
        }
        for(int j=0;j<n;j++){
            if(compare&&*obj->dst[j]!=dst[j]){
                if(different++<8)fprintf(stderr,"BIND_DIFF %s [%d] %.17g %.17g\n",b->name,j,*obj->dst[j],dst[j]);
            }
            *obj->dst[j]=dst[j];
        }
        /* CAPtemp reloads this copy on every temperature pass. This is
         * the second write made by the native CAPparam(CAP_CAP). */
        if(obj->mirror)*obj->mirror=dst[0];
    }
    if(compare)fc(!different,"first row did not exactly match");
}
static int getoption_f(const char *k,int def){
    const char *q=getenv(k);return q?atoi(q):def;
}
static uint64_t mono_f(void){
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000ULL+t.tv_nsec;
}
extern char *ft_rawfile;
static void launch_f(int ix,int retry,int slot){
    static char rawname[150],logname[150];
    snprintf(rawname,sizeof(rawname),"test_%03d.raw",ix+1);
    snprintf(logname,sizeof(logname),"test_%03d.log",ix+1);
    FILE *f=freopen(logname,"wb",stdout);
    fc(f&&dup2(STDOUT_FILENO,STDERR_FILENO)>=0,"child log");
    ft_rawfile=rawname;
    apply_f(ix,0);
    if(!retry){
        if(getenv("H2_PREDICT")){
            if(!ix)setenv("H2_PUBLISH","op0",1);
            else {
                if(getoption_f("H2_ONE",0)){
                    uint64_t t=mono_f();
                    while(access("op0",F_OK)&&mono_f()-t<180000000ULL)usleep(100);
                    fprintf(stderr,"CASEPACK dc_wait_us=%.3f\n",(mono_f()-t)*1.e-3);
                }
                setenv("H2_GUESS","op0",1);
            }
        }
        if(getenv("H2_TRANSFER")){
            if(!ix)setenv("H2_HISTORY_OUT","guide.bin",1);
            else setenv("H2_HISTORY_IN","guide.bin",1);
        }
        if(ix||getoption_f("H2_VECTOR",0))setenv("H2_WATCH","1",1);
    }else{
        unsetenv("H2_VECTOR");unsetenv("H2_PREDICT");unsetenv("H2_TRANSFER");
        unsetenv("H2_WATCH");unsetenv("H2_GUESS");unsetenv("H2_CHORD");
    }
    fprintf(stderr,"CASEPACK row=%d slot=%d recovery=%d\n",ix+1,slot,retry);
}
typedef struct{pid_t pid;int ix,retry;uint64_t start,first;} Active;
static void master_f(const char *file){
    read_plan_f(file);
    char *test=getenv("H2_DUMP_ROWS");
    if(test){
        for(int i=0;i<100;i++){
            apply_f(i,0);char where[4096];
            fc(snprintf(where,sizeof where,"%s/%03d.sp.tsv",test,i+1)<(int)sizeof where,"path");
            dump_f(where);
        }
        fflush(NULL);_exit(0);
    }
    apply_f(0,1);
    const int n=getoption_f("H2_CASES",100),cpus=getoption_f("H2_CLIENTS",16);
    fc(n>=1&&n<=100&&cpus>=1&&cpus<=n,"count");
    for(int i=0;i<n;i++)schedule[i]=i;
    const char *arr=getenv("H2_SCHEDULE");
    if(arr){
        int used[100]={0};FILE *f=fopen(arr,"r");fc(f!=NULL,"schedule");
        for(int i=0;i<n;i++){
            int k;fc(fscanf(f,"%d",&k)==1&&k>=0&&k<n&&!used[k],"schedule value");
            schedule[i]=k;used[k]=1;
        }
        fc(!schedule[0],"anchor first");fclose(f);
    }
    fflush(NULL);
    signal(SIGCHLD,SIG_DFL);
    Active a[100];memset(a,0,sizeof a);
    int done=0,head=0;
    while(done<n){
        for(int i=0;i<cpus;i++)if(!a[i].pid&&(head<n||a[i].retry)){
            if(!a[i].retry){a[i].ix=schedule[head++];a[i].start=mono_f();a[i].first=0;}
            pid_t pid=fork();fc(pid>=0,"fork");
            if(!pid){launch_f(a[i].ix,a[i].retry,i);return;}
            a[i].pid=pid;
        }
        int status;pid_t child;
        do{child=waitpid(-1,&status,0);}while(child<0&&errno==EINTR);
        fc(child>0,"wait");
        uint64_t stop=mono_f();
        int id=0;
        while(id<cpus&&a[id].pid!=child)id++;
        fc(id<cpus,"pid");Active *r=&a[id];r->pid=0;
        int rc=WIFEXITED(status)?WEXITSTATUS(status):254;
        if((rc==1||rc==97)&&!r->retry){
            r->retry=1;r->first=stop;
            char weak[72],bad[72];snprintf(weak,sizeof weak,"test_%03d.log",r->ix+1);
            snprintf(bad,sizeof bad,"test_%03d.failed.log",r->ix+1);
            fc(!rename(weak,bad),"log");continue;
        }
        dprintf(STDOUT_FILENO,"FCASE %d %d %d %d %llu %llu %llu\n",r->ix+1,id,rc,r->retry,
           (unsigned long long)r->start,(unsigned long long)stop,(unsigned long long)r->first);
        fc(!rc,"child simulation failed");
        r->retry=0;done++;
    }
    _exit(0);
}
