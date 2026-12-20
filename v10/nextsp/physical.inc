/* Install after the parser has generated all numeric instance bindings.
   The only accepted DC-invisible parameters are pure, positive, linear
   capacitors of the schema-locked, no-UIC circuit. Do not generalize to
   parameters touching a DC-dependent device, e.g. MOSFET geometry. */
#include <stddef.h>
static unsigned char nx_cap_only[92];
static int nx_group_limit,nx_parallel;
static pid_t nx_member[100];
static int nx_parent;
static unsigned char nx_header[65536];
static off_t nx_header_size;
extern FILE *rawfileFp;
/* Freeze the empty file header ONCE, before any parent or child is
   allowed to export a single sample. Referencing the shared fd offset
   after fork is racy when branches are allowed to run concurrently. */
static int nx_record_header(void){
    if(!rawfileFp||fflush(NULL))return 0;
    char old[80];snprintf(old,sizeof(old),"test_%03d.raw",group_case+1);
    int in=open(old,O_RDONLY|O_NOFOLLOW);
    if(in<0)return 0;
    struct stat a,b;
    off_t pos=ftello(rawfileFp);
    int good=!fstat(in,&a)&&!fstat(fileno(rawfileFp),&b)&&a.st_ino==b.st_ino&&a.st_dev==b.st_dev
          &&pos>=0&&pos<=(off_t)sizeof(nx_header)&&a.st_size==pos&&
          pread(in,nx_header,pos,0)==pos;
    close(in);
    nx_header_size=good?pos:0;
    return good;
}
static int nx_redirect(int row){
    static char name[80];
    snprintf(name,sizeof(name),"test_%03d.raw",row+1);
    int out=open(name,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    if(out<0||write(out,nx_header,nx_header_size)!=nx_header_size||
       dup2(out,fileno(rawfileFp))<0||fseeko(rawfileFp,nx_header_size,SEEK_SET))return 0;
    close(out);ft_rawfile=name;
    return 1;
}
static void nx_scope(void){
    nx_group_limit=getoption_f("NS_SPLIT",0);
    nx_parallel=getoption_f("NS_FAN",0);
    fc(nx_group_limit>=0&&nx_group_limit<=100,"dc fanout scope");
    if(nx_group_limit==0){nx_group_limit=3;return;}
    fc(!getenv("NS_DIR")&&!getenv("NS_CROSS"),"exclusive dc equivalence");
    unsigned char dc[92]={0},capacitor[92]={0};
    for(int i=0;i<49;i++){
        const Binding *b=&ops[i];
        if(b->kind==2)capacitor[b->l]=1;
        else dc[b->l]=1;
        if(b->kind==1){dc[b->m]=1;dc[b->w]=1;}
    }
    for(int j=0;j<92;j++)nx_cap_only[j]=capacitor[j]&&!dc[j];
}
static int nx_same_dc(int a,int b){
    for(int k=0;k<92;k++)if(!nx_cap_only[k]&&rowdata[a][k]!=rowdata[b][k])return 0;
    return 1;
}
static int nx_adjust_caps(CKTcircuit *c,int parent,int child){
    if(!memcmp(rowdata[parent],rowdata[child],sizeof(rowdata[0])))return 0;
    if(!c||c->CKTtime!=0.||!c->CKTstate0||!c->CKTstate1||!c->CKTrhsOld||
       c->CKTmode!=(MODETRAN|MODEINITTRAN))return -1;
    int n=0;
    for(int i=0;i<49;i++){
        const Binding *b=&ops[i];FBind *o=resolved[i];
        if(b->kind!=2||!nx_cap_only[b->l]||rowdata[parent][b->l]==rowdata[child][b->l])continue;
        CAPinstance *d=(CAPinstance*)((char*)o->dst[0]-offsetof(CAPinstance,CAPcapac));
        if(o->mirror!=&d->CAPcapacinst||!d->CAPcapGiven||d->CAPicGiven||
           d->CAPcapacinst!=decimal_input(rowdata[parent][b->l])||
           d->CAPcapac!=d->CAPcapacinst||d->CAPscale!=1.)return -2;
        double value=decimal_input(rowdata[child][b->l]);
        double v=c->CKTrhsOld[d->CAPposNode]-c->CKTrhsOld[d->CAPnegNode];
        if(!isfinite(value)||!(value>0.)||!isfinite(v))return -3;
        int q=d->CAPqcap;
        /* CAPload records q even in DC. Require its exact old value before
           replacing both CKTstate0 and the copied state1 at time zero. */
        if(c->CKTstate0[q]!=d->CAPcapac*v||c->CKTstate1[q]!=c->CKTstate0[q])return -4;
        d->CAPcapacinst=d->CAPcapac=value;
        c->CKTstate0[q]=c->CKTstate1[q]=value*v;
        n++;
    }
    return n>0?n:-5;
}
static void nx_join_one(int j,pid_t p){
    int status;pid_t child;
    do{child=waitpid(p,&status,0);}while(child<0&&errno==EINTR);
    HHChild *a=hh_children+j;
    a->stop=mono_f();a->attempt=1;
    if(child==p&&WIFEXITED(status)&&!WEXITSTATUS(status))a->complete=1;
    else{
        char source[80],failed[80];
        snprintf(source,sizeof(source),"test_%03d.log",j+1);
        snprintf(failed,sizeof(failed),"test_%03d.snapshot.log",j+1);
        if(rename(source,failed)&&errno!=ENOENT)_exit(92);
    }
}
static void nx_join(void){
    if(nx_parent!=getpid())return;
    int n=0;
    for(int j=0;j<100;j++)if(nx_member[j]>0){
        nx_join_one(j,nx_member[j]);n+=hh_children[j].complete;
    }
    fprintf(stderr,"CASEPACK share_emitted=%d\n",n);
}
void hh_checkpoint(CKTcircuit *c){
    if(!group_ready||group_done)return;
    group_done=1;
    if(!nx_record_header())return;
    int count=0;
    if(nx_parallel){nx_parent=getpid();fc(atexit(nx_join)==0,"snapshot wait");}
    for(int j=group_next[group_case];j>=0;j=group_next[j]){
        if(!nx_same_dc(group_case,j)||fflush(NULL))continue;
        HHChild *a=hh_children+j;a->start=mono_f();
        pid_t p=fork();
        if(p<0)continue;
        if(!p){
            char log[80];snprintf(log,sizeof(log),"test_%03d.log",j+1);
            if(!freopen(log,"wb",stdout)||dup2(STDOUT_FILENO,STDERR_FILENO)<0)_exit(92);
            fprintf(stderr,"CASEPACK row=%d slot=%d recovery=0 share_clone=1 share_parent=%d\n",j+1,group_slot,group_case+1);
            int changed=nx_adjust_caps(c,group_case,j);
            fprintf(stderr,"NXEXT cap_rebind=%d\n",changed);
            if(changed<0||!nx_redirect(j))_exit(92);
            /* The DC slot belongs to the parent. Sibling transients run
               independently on CPU, with no shared GPU request state. */
            extern int ns_gpu,ns_tr,ns_backend,ns_ix;
            ns_gpu=ns_tr=ns_backend=0;ns_ix=j;
            return;
        }
        if(nx_parallel)nx_member[j]=p;
        else{nx_join_one(j,p);count+=a->complete;}
    }
    if(!nx_parallel)fprintf(stderr,"CASEPACK share_emitted=%d\n",count);
}
