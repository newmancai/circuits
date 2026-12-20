/* Optional numerical experiment. Correct dominant shunts in the original
 * KLU solution, then propagate exactly represented +/-1 voltage constraints.
 * Never change the matrix or adjust a non-dominant or ambiguous shunt.
 * A single planar topology is owned by one simulation process. */
typedef struct {int pos,col;} HHEntry;
typedef struct {int i,j,k,vi,vj;} HHSource;
static const int *hg_p,*hg_i;
static int hg_diag,hg_dpos,hg_n,hg_num,hg_mode,hg_ns,hg_used,hg_bad;
static HHEntry hg_list[1024];
static HHSource hg_sources[128];
static double hg_max;
static void hg_report(void){
    fprintf(stderr,"CASEPACK shunt_row=%d sources=%d applied=%d discarded=%d correction_v=%.12g\n",
        hg_diag+1,hg_ns,hg_used,hg_bad,hg_max);
}
static void hg_init(KLUmatrix *a){
    hg_diag=-1;hg_ns=hg_n=0;
    atexit(hg_report);
    int n=a->KLUmatrixN;if(n>1024)return;
    const int *p=a->KLUmatrixAp,*r=a->KLUmatrixAi;
    hg_p=p;hg_i=r;hg_num=n;
    const double *x=a->KLUmatrixAx;
    int count[1024]={0};HHSource tmp[1024];
    for(int col=0;col<n;col++)for(int k=p[col];k<p[col+1];k++){
        int i=r[k];
        if(i==col&&x[k]>=1.e10){
            if(hg_diag>=0){hg_diag=-1;return;}
            hg_diag=i;hg_dpos=k;
        }
        if(!count[i])tmp[i]=(HHSource){col,-1,i,k,-1};
        else if(count[i]==1){tmp[i].j=col;tmp[i].vj=k;}
        count[i]++;
    }
    if(hg_diag<0)return;
    for(int i=0;i<n;i++)if(count[i]==2&&hg_ns<128&&x[tmp[i].vi]+x[tmp[i].vj]==0.&&
             fabs(x[tmp[i].vi])==1.&&tmp[i].i!=i&&tmp[i].j!=i)hg_sources[hg_ns++]=tmp[i];
    for(int col=0;col<n;col++)for(int k=p[col];k<p[col+1];k++)
        if(r[k]==hg_diag&&col!=hg_diag)hg_list[hg_n++]=(HHEntry){k,col};
}
extern int h2tran;
static void hg_apply(KLUmatrix *a){
    if(!hg_mode || (!h2tran&&hg_mode<3))return;
    if(!hg_p)hg_init(a);
    if(hg_diag<0||hg_p!=a->KLUmatrixAp||hg_i!=a->KLUmatrixAi||hg_num!=a->KLUmatrixN)return;
    const double *v=a->KLUmatrixAx;
    double *x=a->KLUmatrixIntermediate;
    double rhs=hh_b[hg_diag],sum=0.,diag=v[hg_dpos];
    for(int h=0;h<hg_n;h++){
        HHEntry e=hg_list[h];rhs-=v[e.pos]*x[e.col];sum+=fabs(v[e.pos]);
    }
    if(!(diag>=1.e10&&sum<diag*1.e-6))return;
    double est=rhs/diag,diff=fabs(est-x[hg_diag]);
    if(!(diff<=1.e-12)){hg_bad++;return;}
    if(diff>hg_max)hg_max=diff;
    hg_used++;x[hg_diag]=est;
    if(hg_mode==1)return;
    unsigned char seen[1024];
    memset(seen,0,(size_t)hg_num);seen[hg_diag]=1;
    for(int j=0;j<hg_ns;j++){
        int count=0;
        for(int h=0;h<hg_ns;h++){
            HHSource e=hg_sources[h];
            if(seen[e.i]==seen[e.j]||v[e.vi]+v[e.vj]!=0.||fabs(v[e.vi])!=1.)continue;
            int u=seen[e.i]?e.i:e.j,w=seen[e.i]?e.j:e.i;
            double next=x[u]+hh_b[e.k]*v[w==e.j?e.vj:e.vi];
            if(fabs(x[w]-next)<=1.e-12){x[w]=next;seen[w]=1;count++;}
        }
        if(!count)break;
    }
}
