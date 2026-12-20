/* Count the useful contributions entering the original NGSPICE matrix.
   This code runs only in a diagnostic binary and never changes the solver. */
static struct sc_count {
    unsigned long calls, nonzero[H2W], changes[H2W], i_d, i_s, state[3], equal[3];
} sc_stat[2];
static unsigned char sc_prior[2][128][H2W];
static int sc_configured;
static void sc_report(void){
    for(int b=0;b<2;b++){
        struct sc_count *c=sc_stat+b;
        fprintf(stderr,"STENCIL phase=%d devices=%lu drain=%lu source=%lu old=%lu same=%lu prev=%lu sameprev=%lu pred=%lu samepred=%lu\n",
            b,c->calls,c->i_d,c->i_s,c->state[0],c->equal[0],c->state[1],c->equal[1],c->state[2],c->equal[2]);
        const int group[]={__ACTIVE__};
        for(unsigned i=0;i<sizeof(group)/sizeof(int);i++){
            int j=group[i];fprintf(stderr,"POSITIONS phase=%d index=%d nonzero=%lu changes=%lu\n",b,j,c->nonzero[j],c->changes[j]);
        }
    }
}
static void sc_inputs(const H2Mos *h,const CKTcircuit *c,int off,const double *d,int dc){
    struct sc_count *z=sc_stat+dc;
    if(!sc_configured){
        if(atexit(sc_report))_exit(101);
        sc_configured=1;
    }
    for(int q=0;q<3;q++){
        if(q==1&&(dc||!c->CKTstate1))continue;
        if(q==2&&!(h->CKTmode&MODEINITPRED))continue;
        const double *x=c->CKTstates[q]+off;
        int ok=1;
        for(int j=0;j<28;j++){
            if(j>=11&&j!=27&&!(j<17&&q==1))continue;
            if(q==1&&!(h->CKTmode&(MODEINITPRED|MODEINITTRAN))&&(j<11||j>16))continue;
            if(memcmp(x+j,d+(H2M+q*H2S+j)*H2T,8))ok=0;
        }
        z->state[q]++;z->equal[q]+=ok;
    }
}
static void sc_outputs(const double *r,int i,int dc){
    struct sc_count *z=sc_stat+dc;
    z->calls++;z->i_d+=r[74*H2T]!=0.||r[75*H2T]!=0.||r[76*H2T]!=0.||r[77*H2T]!=0.;
    z->i_s+=r[82*H2T]!=0.||r[83*H2T]!=0.||r[84*H2T]!=0.||r[85*H2T]!=0.;
    const int active[]={__ACTIVE__};
    for(unsigned a=0;a<sizeof(active)/sizeof(int);a++){
        int j=active[a];int occ=r[j*H2T]!=0.;
        z->nonzero[j]+=occ;
        if(i>=128)_exit(115);
        z->changes[j]+=occ!=sc_prior[dc][i][j];sc_prior[dc][i][j]=occ;
    }
}
