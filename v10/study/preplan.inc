/* Local FP64 numeric update after KLU chooses each new pivot sequence.
   The order of elimination is taken from the live numeric object. No
   cached numeric value is used. One NGSPICE process owns one context.
   Fallback if the matrix is complex, exceeds the plan, or a pivot fails.
   A shadow mode recomputes the entire factor with the library every time. */
#include <immintrin.h>
#include <stdint.h>
#include <math.h>
enum { KF_N=256,KF_Z=3584 };
typedef struct {
    int first,count,base,j,len,upper;
    double *l,*u;
    const int *li,*ui;
} KFColumn;
typedef struct {
    KLUmatrix *matrix;
    klu_symbolic *symbolic;
    klu_numeric *numeric;
    int *ap,*ai,n,nz,moff,valid;
    KFColumn cols[KF_N];
    int dst[KF_Z],ord[KF_Z],off[KF_Z],norm[KF_Z];
    double scaled[KF_Z],x[KF_N];
} KFPlan;
static KFPlan kf_p;
static int kf_mode=-1,kf_builds,kf_calls,kf_ok,kf_shadow,kf_unsupported,kf_bad,kf_ops;
static void kf_report(void){
    fprintf(stderr,"CASEPACK plan_n=%d plan_nz=%d plan_off=%d plan_pairs=%d plan_built=%d plan_calls=%d plan_hits=%d plan_shadow=%d plan_stop=%d plan_bad=%d\n",
        kf_p.n,kf_p.nz,kf_p.moff,kf_ops,kf_builds,kf_calls,kf_ok,kf_shadow,kf_unsupported,kf_bad);
}
static void kf_clear(void){kf_p.valid=0;}
static int kf_setup(KLUmatrix *a){
    KFPlan *p=&kf_p;klu_symbolic *s=a->KLUmatrixSymbolic;klu_numeric *u=a->KLUmatrixNumeric;
    p->valid=0;kf_builds++;
    if(!s||!u||!s->n||s->n>KF_N||fc_enabled||!fc_plan(a))return 0;
    int *ap=a->KLUmatrixAp,*ai=a->KLUmatrixAi;
    p->matrix=a;p->symbolic=s;p->numeric=u;p->ap=ap;p->ai=ai;
    p->n=s->n;p->nz=ap[s->n];
    if(p->nz>KF_Z||s->nzoff!=u->nzoff||s->R[0]!=0||s->R[s->nblocks]!=s->n)return 0;
    int use=0,off=0;kf_ops=0;
    for(int z=0;z<p->nz;z++)p->norm[z]=u->Pinv[ai[z]];
    for(int b=0;b<s->nblocks;b++){
        int begin=s->R[b],end=s->R[b+1],width=end-begin;
        if(width<1)return 0;
        for(int k=begin;k<end;k++){
            KFColumn *c=p->cols+k;
            int orig=s->Q[k];
            c->base=begin;c->j=k-begin;c->first=use;
            for(int z=ap[orig];z<ap[orig+1];z++){
                int q=p->norm[z]-begin;
                if(q<0){
                    if(off>=s->nzoff||u->Offi[off]!=q+begin)return 0;
                    p->off[off++]=z;
                }else{
                    if(q>=width||use>=p->nz)return 0;
                    p->dst[use]=q;p->ord[use++]=z;
                }
            }
            c->count=use-c->first;
            c->len=c->upper=0;
            if(width==1){if(c->count!=1)return 0;continue;}
            double *mem=(double*)u->LUbx[b];
            c->len=u->Llen[k];c->upper=u->Ulen[k];
            if(c->len){
                c->li=(const int*)(mem+u->Lip[k]);c->l=mem+u->Lip[k]+(c->len+1)/2;
                for(int j=0;j<c->len;j++)if(c->li[j]<=c->j||c->li[j]>=width)return 0;
            }
            if(c->upper){
                c->ui=(const int*)(mem+u->Uip[k]);c->u=mem+u->Uip[k]+(c->upper+1)/2;
                for(int j=0;j<c->upper;j++){
                    int t=c->ui[j];
                    if(t<0||t>=c->j)return 0;
                    kf_ops+=p->cols[begin+t].len;
                }
            }
        }
    }
    if(use+off!=p->nz||off!=s->nzoff)return 0;
    p->moff=off;p->valid=1;return 1;
}
__attribute__((target("avx512f,avx512dq,avx2"),optimize("O3,fp-contract=off")))
static int kf_numeric(KFPlan *p,KLUmatrix *a){
    double *restrict row=p->numeric->Rs,*restrict diag=p->numeric->Udiag;
    double *restrict f=p->numeric->Offx,*restrict x=p->x;
    double *restrict input=a->KLUmatrixAx,*restrict scaled=p->scaled;
    const int n=p->n,nz=p->nz;
    memset(row,0,n*sizeof(double));memset(x,0,n*sizeof(double));
    for(int z=0;z<nz;z++){
        int r=p->norm[z];double q=fabs(input[z]);
        row[r]=row[r]>q?row[r]:q;
    }
    for(int i=0;i<n;i++)if(row[i]==0.)row[i]=1.;
    int t=0;
    for(;t+8<=nz;t+=8){
        __m256i perm=_mm256_loadu_si256((const __m256i*)(p->norm+t));
        __m512d d=_mm512_i32gather_pd(perm,row,8);
        __m512d v=_mm512_loadu_pd(input+t);
        _mm512_storeu_pd(scaled+t,_mm512_div_pd(v,d));
    }
    for(;t<nz;t++)scaled[t]=input[t]/row[p->norm[t]];
    for(int k=0;k<p->moff;k++)f[k]=scaled[p->off[k]];
    for(int k=0;k<n;k++){
        const KFColumn *c=p->cols+k;
        for(int z=c->first;z<c->first+c->count;z++)x[p->dst[z]]=scaled[p->ord[z]];
        for(int l=0;l<c->upper;l++){
            int r=c->ui[l];double q=x[r];x[r]=0.;c->u[l]=q;
            const KFColumn *src=p->cols+c->base+r;
            int len=src->len;
            for(int j=0;j<len;j++)x[src->li[j]]-=src->l[j]*q;
        }
        double d=x[c->j];diag[k]=d;x[c->j]=0.;
        if(__builtin_expect(!isfinite(d)||d==0.,0))return 0;
        for(int j=0;j<c->len;j++){
            int r=c->li[j];c->l[j]=x[r]/d;x[r]=0.;
        }
    }
    return 1;
}
static int kf_run(KLUmatrix *a){
    if(kf_mode<0){
        kf_mode=getenv("H2_KF")?atoi(getenv("H2_KF")):0;
        if(kf_mode)atexit(kf_report);
    }
    if(!kf_mode)return 0;
    kf_calls++;
    if(!a||a->KLUmatrixIsComplex||!a->KLUmatrixCommon||a->KLUmatrixCommon->status!=KLU_OK||
       a->KLUmatrixCommon->scale!=2||fc_enabled){kf_unsupported++;return 0;}
    KFPlan *p=&kf_p;
    if(!p->valid||p->matrix!=a||p->symbolic!=a->KLUmatrixSymbolic||p->numeric!=a->KLUmatrixNumeric||
       p->ap!=a->KLUmatrixAp||p->ai!=a->KLUmatrixAi){
        if(!kf_setup(a)){kf_unsupported++;return 0;}
    }
    if(!kf_numeric(p,a)){
        if(getenv("H2_DC_TRACE"))fprintf(stderr,"H2PIVOT bad call=%d block=%d\n",kf_calls,kf_builds);
        kf_clear();kf_bad++;return 0;
    }
    klu_common *ctl=a->KLUmatrixCommon;
    ctl->numerical_rank=-1;ctl->singular_col=-1;ctl->nrealloc=0;ctl->status=KLU_OK;
    kf_ok++;
    if(kf_mode==2){
        double tmp[FC_SIZE];int at=0;
        for(int j=0;j<fc_ranges;j++){
            FCRange q=fc_range[j];memcpy(tmp+at,q.address,8*q.length);at+=q.length;
        }
        if(!klu_refactor(p->ap,p->ai,a->KLUmatrixAx,p->symbolic,p->numeric,ctl)||ctl->status!=KLU_OK)_exit(90);
        at=0;
        for(int j=0;j<fc_ranges;j++){
            FCRange q=fc_range[j];
            if(memcmp(tmp+at,q.address,8*q.length)){
                fprintf(stderr,"KLU plan mismatch: update %d, segment %d\n",kf_ok,j);_exit(91);
            }
            at+=q.length;
        }
        kf_shadow++;
    }
    return 1;
}
