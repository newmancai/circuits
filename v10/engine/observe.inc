/* Validation hook for the real-valued KLU path, after GMIN stamping.
 * Check in original units before restoring collapsed node numbering. */
#include <stdlib.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static int hh_check=-1,hh_count,hh_skipped;
static double hh_eta,hh_berr,hh_abs,hh_b[1024],hh_last_eta,hh_last_comp,hh_last_norm;
static double hh_acc_eta,hh_acc_comp,hh_acc_norm;
static int hh_accepted,hh_seen,hh_latest=-1,hh_lost,hh_bad;
static int hh_last_row,hh_last_absrow,hh_peakrow,hh_peaka;
static double hh_last_den,hh_worst_den;
static void hh_end(void){
    fprintf(stderr,"CASEPACK component_row=%d component_den=%.12g abs_row=%d\n",hh_peakrow,hh_worst_den,hh_peaka);
    fprintf(stderr,"CASEPACK checked_points=%d accepted_eta=%.12g accepted_component=%.12g accepted_norm=%.12g no_solve=%d large_eta=%d\n",
       hh_accepted,hh_acc_eta,hh_acc_comp,hh_acc_norm,hh_lost,hh_bad);
    fprintf(stderr,"CASEPACK validations=%d untested=%d max_eta=%.12g max_component=%.12g max_norm=%.12g\n",
       hh_count,hh_skipped,hh_eta,hh_berr,hh_abs);
}
static void hh_begin_solve(KLUmatrix *a){
    if(hh_check<0){
        const char *mode=getenv("H2_VERIFY");
        hh_check=mode?atoi(mode):0;
        if(hh_check)atexit(hh_end);
    }
    hh_seen++;
    if(hh_check&&a->KLUmatrixN<=1024)
        memcpy(hh_b,a->KLUmatrixIntermediate,a->KLUmatrixN*sizeof(double));
}
static void hh_evaluate(KLUmatrix *a){
    if(!hh_check)return;
    int n=a->KLUmatrixN;
    if(n>1024||!n){hh_skipped++;return;}
    double *x=a->KLUmatrixIntermediate,*v=a->KLUmatrixAx;
    int *p=a->KLUmatrixAp,*i=a->KLUmatrixAi;
    double row[1024],res[1024],w[1024],nm=0,nr=0,nx=0,nb=0,comp=0;
    for(int j=0;j<n;j++){
        res[j]=-hh_b[j];w[j]=fabs(hh_b[j]);row[j]=0.;
        if(!isfinite(w[j])||!isfinite(x[j]))exit(97);
        if(w[j]>nb)nb=w[j];if(fabs(x[j])>nx)nx=fabs(x[j]);
    }
    for(int j=0;j<n;j++)for(int l=p[j];l<p[j+1];l++){
        int u=i[l];double z=v[l]*x[j];
        row[u]+=fabs(v[l]);res[u]+=z;w[u]+=fabs(z);
    }
    for(int j=0;j<n;j++){
        double z=fabs(res[j]);
        if(!isfinite(z)||!isfinite(w[j])||!isfinite(row[j]))exit(97);
        if(z>nr){nr=z;hh_last_absrow=j+1;}
        if(row[j]>nm)nm=row[j];
        if(w[j]&&z>comp*w[j]){comp=z/w[j];hh_last_row=j+1;hh_last_den=w[j];}
    }
    double den=nm*nx+nb;
    if(!isfinite(den))exit(97);
    double eta=den?nr/den:nr;
    if(eta>hh_eta)hh_eta=eta;if(nr>hh_abs)hh_abs=nr;if(comp>hh_berr)hh_berr=comp;
    hh_count++;
    hh_bad+=eta>1.e-10;
    hh_last_eta=eta;hh_last_norm=nr;hh_last_comp=comp;
}
static int hh_ok;
static void hh_after_solve(KLUmatrix *a){
    hh_ok=hh_seen;
    if(hh_check&&hh_check!=3)hh_evaluate(a);
}
void hh_accepted_point(KLUmatrix *a){
    if(hh_check<=0)return;
    if(!a||!hh_seen||hh_seen==hh_latest||hh_seen!=hh_ok||a->KLUmatrixN>1024){
        hh_lost++;if(hh_check>=2)exit(97);return;
    }
    if(hh_check==3)hh_evaluate(a);
    hh_latest=hh_seen;
    hh_accepted++;
    if(hh_acc_eta<hh_last_eta)hh_acc_eta=hh_last_eta;
    if(hh_acc_comp<hh_last_comp){hh_acc_comp=hh_last_comp;hh_peakrow=hh_last_row;hh_worst_den=hh_last_den;}
    if(hh_acc_norm<hh_last_norm){hh_acc_norm=hh_last_norm;hh_peaka=hh_last_absrow;}
    if(hh_check>=2&&hh_last_eta>1e-10){
        fprintf(stderr,"SOLVE_GUARD eta=%g solve=%d\n",hh_last_eta,hh_count);
        exit(97);
    }
}
