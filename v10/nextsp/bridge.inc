/* Shared local predictor. The donor is always computed in this request
   using the ordinary NIiter path. No ground truth is visible here. */
#include <sys/mman.h>
#include <unistd.h>
#include <linux/futex.h>
#include <sys/syscall.h>
#include <errno.h>
#include <limits.h>
#include <time.h>
#define NB_RANK 32
#define NB_STATES 4096
typedef struct {
    int status,nstate,usable;
    double x[126],state[NB_STATES],a[759];
    RcWork factor;
} NbDeck;
static NbDeck *nb_all;
static int nb_mode,nb_anchor[100],nb_radius,nb_delta[100],nb_id,nb_k,nb_asked,nb_seeded,nb_fix,nb_rank,nb_refuse;
static int nb_signal,nb_rootcpu,nb_root;
int nb_cpu_anchor(void){return nb_root&&nb_rootcpu;}
static uint64_t nb_wait,nb_cost;
static double nb_scale,nb_pre,nb_post;
int nb_apply;
/* Target has been seeded. No donor layout or factor is used by the service. */
extern int ns_retry;
int nb_target_active(void){return nb_seeded&&!ns_retry;}
extern int ns_ix;
static int nb_get(const char *name,int fallback){
    const char *p=getenv(name);return p?atoi(p):fallback;
}
void nb_plan(const double *data,int count,int *order,int jobs,const int *owner){
    nb_mode=nb_get("NS_CROSS",0);
    if(!nb_mode)return;
    nb_signal=nb_get("NS_SIGNAL",1);nb_rootcpu=nb_get("NS_ROOTCPU",1);
    if((unsigned)nb_signal>1||(unsigned)nb_rootcpu>1)_exit(109);
    int m=nb_get("NS_CENTERS",1);
    nb_radius=nb_get("NS_RADIUS",92);
    if(jobs<1||jobs>100||count>100||m<1||m>32||nb_radius<0||nb_mode<1||nb_mode>5)_exit(109);
    if(m>jobs)m=jobs;
    int best[100],center[100],used[100]={0},d[100][100];
    for(int i=0;i<count;i++){
        best[i]=100;
        for(int j=0;j<count;j++){
            int mismatch=0;
            for(int f=0;f<92;f++)mismatch+=data[92*i+f]!=data[92*j+f];
            d[i][j]=mismatch;
        }
    }
    /* Greedy discrete k-median. Use the actual current batch and leave
       identical rows together under the V2 snapshot owner. */
    for(int t=0;t<m;t++){
        int low=1000000,at=-1;
        for(int j=0;j<jobs;j++){
            int i=order[j];if(used[i])continue;
            int s=0;for(int v=0;v<count;v++)s+=d[i][v]<best[v]?d[i][v]:best[v];
            if(s<low||(s==low&&i<at)){at=i;low=s;}
        }
        used[at]=1;center[t]=at;
        for(int j=0;j<count;j++)if(d[at][j]<best[j]||j==at){best[j]=d[at][j];nb_anchor[j]=at;}
    }
    int tail=m;
    for(int j=0;j<jobs;j++)if(!used[order[j]])center[tail++]=order[j];
    memcpy(order,center,jobs*sizeof(int));
    for(int j=0;j<count;j++){
        nb_delta[j]=d[j][nb_anchor[j]];
        if(owner[j]!=j)nb_anchor[j]=nb_anchor[owner[j]];
    }
    nb_all=mmap(NULL,sizeof(NbDeck)*count,PROT_READ|PROT_WRITE,MAP_SHARED|MAP_ANONYMOUS,-1,0);
    if(nb_all==MAP_FAILED)_exit(109);
}
static void nb_report(void){
    fprintf(stderr,"NXEXT donor=%d rootcpu=%d signalmode=%d\n",nb_root,nb_rootcpu,nb_signal);
    fprintf(stderr,"NXEXT source=%d distance=%d requested=%d seeded=%d corrected=%d rank=%d refused=%d waitbridge=%llu costbridge=%llu amplitude=%.10g prebridge=%.10g postbridge=%.10g\n",
        nb_id+1,nb_k,nb_asked,nb_seeded,nb_fix,nb_rank,nb_refuse,
        (unsigned long long)nb_wait,(unsigned long long)nb_cost,nb_scale,nb_pre,nb_post);
}
/* Publish the final DC result to all waiting processes. FUTEX_WAIT
   compares the word with zero atomically when putting a task to sleep.
   A ready publication between the acquire and the syscall is safe. */
static void nb_notify(NbDeck *d,int status){
    __atomic_store_n(&d->status,status,__ATOMIC_RELEASE);
    if(nb_signal&&syscall(SYS_futex,&d->status,FUTEX_WAKE,INT_MAX,NULL,NULL,0)<0)_exit(109);
}
static void nb_wait_for(NbDeck *d,uint64_t start){
    if(!nb_signal){
        while(!__atomic_load_n(&d->status,__ATOMIC_ACQUIRE)&&rc_clock()-start<200000000ull)usleep(100);
        return;
    }
    while(!__atomic_load_n(&d->status,__ATOMIC_ACQUIRE)){
        uint64_t elapsed=rc_clock()-start;
        /* The watchdog is a failure, never a choice of numerical path. */
        if(elapsed>=10000000000ull){
            if(__atomic_load_n(&d->status,__ATOMIC_ACQUIRE))return;
            fprintf(stderr,"NX_DONOR_TIMEOUT donor=%d client=%d\n",nb_id+1,ns_ix+1);
            _exit(109);
        }
        uint64_t rem=10000000000ull-elapsed;
        struct timespec timeout={rem/1000000000ull,rem%1000000000ull};
        if(syscall(SYS_futex,&d->status,FUTEX_WAIT,0,&timeout,NULL,0)<0&&
           errno!=EAGAIN&&errno!=EINTR&&errno!=ETIMEDOUT)_exit(109);
    }
}
int nb_begin(double *old,double *state,int n,int states){
    if(!nb_mode||ns_retry||!nb_all||ns_ix<0||n!=127||states<=0||states>NB_STATES)return 0;
    nb_id=nb_anchor[ns_ix];nb_k=nb_delta[ns_ix];
    if(atexit(nb_report))_exit(109);
    nb_root=ns_ix==nb_id;
    if(nb_root||nb_k>nb_radius)return 0;
    NbDeck *d=nb_all+nb_id;nb_asked=1;
    uint64_t t=rc_clock();
    nb_wait_for(d,t);
    nb_wait=rc_clock()-t;
    if(__atomic_load_n(&d->status,__ATOMIC_ACQUIRE)!=1||d->nstate!=states)return 0;
    memcpy(old+1,d->x,sizeof(d->x));old[0]=0.;
    if(nb_mode>=2)memcpy(state,d->state,states*sizeof(double));
    nb_seeded=1;
    nb_apply=nb_mode>=3&&d->usable;
    return 1;
}
void nb_publish(KLUmatrix *a,double *old,double *state,int n,int count,int rc){
    if(!nb_mode||!nb_all||ns_ix<0||ns_ix!=nb_anchor[ns_ix])return;
    NbDeck *d=nb_all+ns_ix;
    if(rc||n!=127||count<=0||count>NB_STATES||!a||a->KLUmatrixIsComplex||
       a->KLUmatrixN!=126||memcmp(a->KLUmatrixAp,rc_ap,sizeof rc_ap)||memcmp(a->KLUmatrixAi,rc_ai,sizeof rc_ai)){
        nb_notify(d,-1);return;
    }
    memcpy(d->x,old+1,sizeof(d->x));memcpy(d->state,state,count*sizeof(double));
    d->nstate=count;
    if(nb_mode>=3){
        memcpy(d->a,a->KLUmatrixAx,758*sizeof(double));d->a[758]=0.;
        d->usable=!rc_factor(&d->factor,d->a);
    }
    nb_notify(d,1);
}
static double nb_residual(KLUmatrix *a,const double *x,const double *rhs,double *res){
    memcpy(res,rhs,126*sizeof(double));
    for(int j=0;j<126;j++)for(int z=rc_ap[j];z<rc_ap[j+1];z++)
        res[rc_ai[z]]-=a->KLUmatrixAx[z]*x[j];
    double norm=0.;
    for(int j=0;j<126;j++){
        if(!isfinite(res[j]))return INFINITY;
        if(fabs(res[j])>norm)norm=fabs(res[j]);
    }
    return norm;
}
static int nb_lowrank(KLUmatrix *a,NbDeck *d,double *v,int r,const int *cols){
    /* U contains differing columns of A-A0. V is the matching selector.
       Multiple RHS use the one shared local/core factorization. */
    if(!r)return 1;
    if(r>NB_RANK)return 0;
    double Y[NB_RANK][126],M[NB_RANK][NB_RANK],w[NB_RANK];
    for(int j=0;j<r;j++){
        double u[126]={0};int col=cols[j];
        for(int z=rc_ap[col];z<rc_ap[col+1];z++)u[rc_ai[z]]=a->KLUmatrixAx[z]-d->a[z];
        rc_solve(&d->factor,d->a,u,Y[j]);
        for(int i=0;i<r;i++)M[i][j]=Y[j][cols[i]]+(i==j);
        w[j]=v[col];
    }
    for(int j=0;j<r;j++){
        int k=j;
        for(int i=j+1;i<r;i++)if(fabs(M[i][j])>fabs(M[k][j]))k=i;
        if(k!=j){
            for(int z=j;z<r;z++){double u=M[k][z];M[k][z]=M[j][z];M[j][z]=u;}
            double u=w[k];w[k]=w[j];w[j]=u;
        }
        if(!(fabs(M[j][j])>1.e-14)||!isfinite(M[j][j]))return 0;
        for(int i=j+1;i<r;i++){
            double t=M[i][j]/M[j][j];
            for(int z=j+1;z<r;z++)M[i][z]-=t*M[j][z];
            w[i]-=t*w[j];
        }
    }
    for(int j=r-1;j>=0;j--){
        for(int k=j+1;k<r;k++)w[j]-=M[j][k]*w[k];
        w[j]/=M[j][j];
        if(!isfinite(w[j]))return 0;
    }
    for(int j=0;j<r;j++)for(int k=0;k<126;k++)v[k]-=Y[j][k]*w[j];
    return 1;
}
int nb_correct(KLUmatrix *a,double *rhs,double *old,double diag){
    nb_apply=0;
    uint64_t t=rc_clock();
    NbDeck *d=nb_all+nb_id;
    if(diag!=0.||a->KLUmatrixN!=126||a->KLUmatrixIsComplex||
        memcmp(a->KLUmatrixAp,rc_ap,sizeof rc_ap)||memcmp(a->KLUmatrixAi,rc_ai,sizeof rc_ai))return 0;
    int cols[126],r=0;
    for(int j=0;j<126;j++){
        for(int k=rc_ap[j];k<rc_ap[j+1];k++)if(a->KLUmatrixAx[k]!=d->a[k]){
            cols[r++]=j;break;
        }
    }
    nb_rank=r;
    double res[126],v[126],candidate[126],max=0.;
    nb_pre=nb_residual(a,d->x,rhs+1,res);
    rc_solve(&d->factor,d->a,res,v);
    if(nb_mode==4&&!nb_lowrank(a,d,v,r,cols)){nb_refuse++;nb_cost=rc_clock()-t;return 0;}
    for(int i=0;i<126;i++){
        if(!isfinite(v[i])){nb_refuse++;return 0;}
        if(i<121&&fabs(v[i])>max)max=fabs(v[i]);
    }
    nb_scale=max;
    /* Bound the predictor displacement. No predicted step is accepted
       in lieu of a nonlinear iteration with the target model. */
    double len=max>.2?.2/max:1.;
    for(int i=0;i<126;i++)candidate[i]=d->x[i]+len*v[i];
    nb_post=nb_residual(a,candidate,rhs+1,res);
    nb_cost=rc_clock()-t;
    if(!(nb_post<nb_pre)||!isfinite(nb_post)||nb_mode==5){nb_refuse++;return 0;}
    memcpy(old+1,candidate,sizeof(candidate));nb_fix++;
    return 1;
}
