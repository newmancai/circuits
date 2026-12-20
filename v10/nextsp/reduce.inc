/* 46 disjoint two-by-two internal drain/source blocks, 29 external voltages
   and five source currents. The tree incidence is checked on every use. */
#include <math.h>
#include <stdint.h>
#include <time.h>
/*INDICES*/
typedef struct {
    double axis,coupling,lower,schur,t0[4],t1[4];
    int swap;
} RcPair;
typedef struct {
    double g[29*29],H[24][24],rowmax[24];
    int piv[24];
    RcPair d[46];
    double weakest;
} RcWork;
static RcWork rc_buf;
static double rc_m[759],rc_trial[126];
static int rc_mode=-1,rc_guard,rc_shadow,rc_requests,rc_commits,rc_fails,rc_refines,rc_checked,rc_disagree;
static int rc_dc,rc_transient,rc_good,rc_lost;
static double rc_worst,rc_maxstep,rc_minp=1.;
static uint64_t rc_ns;
extern int ns_kind,ns_policy,ns_retry;
static uint64_t rc_clock(void){
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static void rc_report(void){
    fprintf(stderr,"NXEXT reduced=%d accepted=%d residualok=%d rejected=%d refine=%d compared=%d changed=%d dc24=%d tr24=%d lost24=%d time24=%llu maxeta24=%.10g maxdelta24=%.10g pivot24=%.10g\n",
        rc_requests,rc_commits,rc_good,rc_fails,rc_refines,rc_checked,rc_disagree,rc_dc,rc_transient,rc_lost,
        (unsigned long long)rc_ns,rc_worst,rc_maxstep,rc_minp);
}
static inline void rc_pair(const RcPair *b,double s,double t,double *x,double *y){
    if(b->swap){double a=s;s=t;t=a;}
    *y=(t-b->lower*s)/b->schur;*x=(s-b->coupling*(*y))/b->axis;
}
__attribute__((target("avx512f,avx2"),noinline,optimize("O3,fp-contract=off")))
static int rc_factor(RcWork *p,const double *m){
    double *g=p->g;
    memset(g,0,sizeof p->g);
    for(int i=0;i<76;i++)g[rc_out[2*i]]=m[rc_out[2*i+1]];
    for(int j=0;j<5;j++){
        const int *s=rc_source+4*j;
        double sign=m[s[0]];
        if(fabs(sign)!=1.||m[s[1]]!=-sign||m[s[2]]!=sign||m[s[3]]!=-sign)return 1;
    }
    for(int h=0;h<46;h++){
        RcPair *b=p->d+h;
        const int *v=rc_blocks+5*h,*adj=rc_inc+20*h;
        double a=m[v[0]],z=m[v[1]],c=m[v[2]],d=m[v[3]];
        b->swap=fabs(c)>fabs(a);
        if(b->swap){double s=a;a=c;c=s;s=z;z=d;d=s;}
        if(!isfinite(a)||a==0.)return 2;
        b->axis=a;b->coupling=z;b->lower=c/a;b->schur=d-b->lower*z;
        if(!isfinite(b->schur)||b->schur==0.)return 2;
        for(int k=0;k<v[4];k++){
            const int *col=adj+5*k;
            double x,y;
            rc_pair(b,m[col[1]],m[col[2]],&x,&y);
            b->t0[k]=x;b->t1[k]=y;
            for(int i=0;i<v[4];i++){
                const int *r=adj+5*i;
                g[r[0]*29+col[0]]-=m[r[3]]*x+m[r[4]]*y;
            }
        }
    }
    double (*H)[24]=p->H;
    memset(H,0,sizeof p->H);
    for(int i=0;i<29;i++)for(int j=0;j<29;j++)H[rc_group[i]][rc_group[j]]+=g[29*i+j];
    p->weakest=1.;
    for(int i=0;i<24;i++){
        double a=0.;
        for(int j=0;j<24;j++){double x=fabs(H[i][j]);if(x>a)a=x;}
        if(!(a>0.)||!isfinite(a))return 3;
        p->rowmax[i]=a;
        for(int j=0;j<24;j++)H[i][j]/=a;
    }
    for(int j=0;j<24;j++){
        int k=j;
        for(int i=j+1;i<24;i++)if(fabs(H[i][j])>fabs(H[k][j]))k=i;
        p->piv[j]=k;
        if(k!=j)for(int t=0;t<24;t++){double v=H[j][t];H[j][t]=H[k][t];H[k][t]=v;}
        if(!(fabs(H[j][j])>1.e-15)||!isfinite(H[j][j]))return 4;
        if(fabs(H[j][j])<p->weakest)p->weakest=fabs(H[j][j]);
        for(int i=j+1;i<24;i++){
            if(H[i][j]==0.)continue;
            double b=H[i][j]/=H[j][j];
            for(int t=j+1;t<24;t++)H[i][t]-=b*H[j][t];
        }
    }
    return 0;
}
__attribute__((target("avx512f,avx2"),noinline,optimize("O3,fp-contract=off")))
static void rc_solve(const RcWork *p,const double *m,const double *rhs,double *x){
    double z[29],off[29]={0},q[24]={0};
    memcpy(z,rhs,sizeof(z));
    for(int h=0;h<46;h++){
        int k=29+2*h;
        rc_pair(p->d+h,rhs[k],rhs[k+1],x+k,x+k+1);
        for(int j=0;j<rc_blocks[h*5+4];j++){
            const int *a=rc_inc+20*h+5*j;
            z[a[0]]-=m[a[3]]*x[k]+m[a[4]]*x[k+1];
        }
    }
    for(int j=0;j<5;j++)off[rc_child[j]]=off[rc_parent[j]]+rhs[121+j]/m[rc_source[4*j]];
    for(int i=0;i<29;i++){
        double v=z[i];
        for(int j=0;j<5;j++)v-=p->g[29*i+rc_child[j]]*off[rc_child[j]];
        q[rc_group[i]]+=v;
    }
    for(int i=0;i<24;i++)q[i]/=p->rowmax[i];
    for(int i=0;i<24;i++){
        int k=p->piv[i];double v=q[i];q[i]=q[k];q[k]=v;
    }
    for(int i=0;i<24;i++)for(int j=0;j<i;j++)q[i]-=p->H[i][j]*q[j];
    for(int i=23;i>=0;i--){
        for(int j=i+1;j<24;j++)q[i]-=p->H[i][j]*q[j];
        q[i]/=p->H[i][i];
    }
    for(int i=0;i<29;i++)x[i]=q[rc_group[i]]+off[i];
    for(int j=4;j>=0;j--){
        int k=rc_child[j];double y=z[k];
        for(int i=0;i<29;i++)y-=p->g[k*29+i]*x[i];
        x[121+j]=y/m[rc_source[4*j+2]];
        z[rc_parent[j]]-=m[rc_source[4*j+3]]*x[121+j];
    }
    for(int h=0;h<46;h++){
        int k=29+2*h;
        for(int j=0;j<rc_blocks[5*h+4];j++){
            double v=x[rc_inc[20*h+5*j]];
            x[k]-=p->d[h].t0[j]*v;x[k+1]-=p->d[h].t1[j]*v;
        }
    }
}
static int rc_quality(const double *m,const double *b,const double *x,double *res){
    double w[126],row[126]={0},nr=0.,na=0.,nx=0.,nb=0.,scale=0.;
    for(int j=0;j<126;j++){
        if(!isfinite(x[j])||!isfinite(b[j]))return 2;
        res[j]=b[j];w[j]=fabs(b[j]);
        if(w[j]>nb)nb=w[j];
        if(fabs(x[j])>nx)nx=fabs(x[j]);
    }
    for(int j=0;j<126;j++)for(int k=rc_ap[j];k<rc_ap[j+1];k++){
        int r=rc_ai[k];double a=m[k],v=a*x[j];
        row[r]+=fabs(a);w[r]+=fabs(v);res[r]-=v;
    }
    for(int i=0;i<126;i++){
        if(!isfinite(res[i])||!isfinite(w[i])||!isfinite(row[i]))return 2;
        if(fabs(res[i])>nr)nr=fabs(res[i]);
        if(row[i]>na)na=row[i];
        double t=fabs(res[i])/(1e-12+1e-6*w[i]);
        if(t>scale)scale=t;
    }
    double den=nx*na+nb;
    if(!isfinite(den))return 2;
    double eta=den>0.?nr/den:nr;
    if(eta>rc_worst)rc_worst=eta;
    return eta>1.e-10||scale>1.;
}
static int rc_try(KLUmatrix *a,const double *b,double g){
    if(!rc_guard){
        if(!a||a->KLUmatrixIsComplex||a->KLUmatrixN!=126||
           memcmp(a->KLUmatrixAp,rc_ap,sizeof rc_ap)||memcmp(a->KLUmatrixAi,rc_ai,sizeof rc_ai))return 0;
        for(int i=1;i<=126;i++)if(a->KLUmatrixNodeCollapsingNewToOld[i]!=i)return 0;
        rc_guard=1;
    }
    memcpy(rc_m,a->KLUmatrixAx,758*sizeof(double));rc_m[758]=0.;
    if(g!=0.)for(int j=0;j<126;j++)if(a->KLUmatrixDiag[j]){
        ptrdiff_t k=a->KLUmatrixDiag[j]-a->KLUmatrixAx;
        if(k<0||k>=758)return 0;
        rc_m[k]+=g;
    }
    if(rc_factor(&rc_buf,rc_m))return 0;
    if(rc_buf.weakest<rc_minp)rc_minp=rc_buf.weakest;
    rc_solve(&rc_buf,rc_m,b,rc_trial);
    double res[126],delta[126];
    for(int k=0;k<2;k++){
        int e=rc_quality(rc_m,b,rc_trial,res);
        if(!e)return 1;
        if(e==2||k==1)return 0;
        rc_refines++;rc_solve(&rc_buf,rc_m,res,delta);
        for(int i=0;i<126;i++)rc_trial[i]+=delta[i];
    }
    return 0;
}
int nx_reduce(KLUmatrix *a,double *rhs,double g,int tr){
    rc_shadow=0;
    if(rc_mode==-1){
        rc_mode=(!ns_retry&&getenv("NS_PHY"))?atoi(getenv("NS_PHY")):0;
        if(rc_mode&&atexit(rc_report))_exit(109);
    }
    if(!rc_mode||(ns_policy>=1&&ns_policy<=3))return 0;
    if((rc_mode==2&&(tr||ns_kind!=2))||(rc_mode==3&&!tr))return 0;
    rc_requests++;rc_dc+=!tr;rc_transient+=!!tr;
    uint64_t start=rc_clock();
    int ok=rc_try(a,rhs+1,g);
    rc_ns+=rc_clock()-start;
    if(!ok){rc_fails++;return 0;}
    rc_good++;
    if(rc_mode==1){rc_shadow=1;return 0;}
    /* Keep accepted-point verification on the original 126 equations. */
    memcpy(a->KLUmatrixAx,rc_m,758*sizeof(double));
    memcpy(a->KLUmatrixIntermediate,rhs+1,126*sizeof(double));
    hh_begin_solve(a);
    memcpy(a->KLUmatrixIntermediate,rc_trial,sizeof(rc_trial));
    hh_after_solve(a);
    memcpy(rhs+1,rc_trial,sizeof(rc_trial));rc_commits++;return 1;
}
void nx_reduced_compare(const double *rhs){
    if(!rc_shadow)return;
    rc_shadow=0;
    double diff=0.;
    for(int j=0;j<126;j++){
        double v=fabs(rhs[j+1]-rc_trial[j])/(1.e-9+1.e-6*fabs(rhs[j+1]));
        if(!isfinite(v)){rc_lost++;return;}
        if(v>diff)diff=v;
    }
    rc_checked++;rc_disagree+=diff>1.;
    if(diff>rc_maxstep)rc_maxstep=diff;
}
