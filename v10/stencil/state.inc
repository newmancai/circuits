/* Keep the device-local SoA state only across adjacent loads in one
 * NIiter. The SPICE integrator and convergence checks retain authoritative
 * state arrays. Disable continuation for a retry, damping, new point, mode
 * reinitialization, unsupported solver or changed state buffers. */
static int sc_mode,sc_check,sc_seen,sc_ready,sc_allow,sc_old;
static unsigned long sc_hits,sc_checks,sc_pads;
static CKTcircuit *sc_prev;
static const double *sc_s0,*sc_s1;
static void sc_log(void){
    fprintf(stderr,"CASEPACK state_hits=%lu state_checked=%lu state_pad=%lu\n",sc_hits,sc_checks,sc_pads);
}
static void sc_setup(void){
    if(sc_seen)return;
    sc_seen=1;
    if(getenv("H2_STENCIL"))sc_mode=atoi(getenv("H2_STENCIL"));
    sc_check=getenv("H2_KF")&&atoi(getenv("H2_KF"))==2;
    if(atexit(sc_log))_exit(114);
}
void sc_begin(CKTcircuit *c,int iteration){
    sc_setup();
    sc_allow=(sc_mode&2)&&sc_ready&&c==sc_prev&&iteration>0&&c->CKTkluMODE&&
       !c->CKTnodeDamping&&c->CKTstate0==sc_s0&&c->CKTstate1==sc_s1&&
       (c->CKTmode&MODEINITFLOAT)&&!(c->CKTmode&(MODEINITPRED|MODEINITTRAN|MODEINITSMSIG|MODEUIC));
    sc_ready=0;
}
int sc_need_old(CKTcircuit *c){
    return (!(sc_mode&1)||c->CKTnodeDamping);
}
static void sc_saved(CKTcircuit *c,int dc){
    sc_ready=!(c->CKTnodeDamping||c->CKTbypass);
    sc_prev=c;sc_s0=c->CKTstate0;sc_s1=c->CKTstate1;sc_old=dc;
}
static inline void sc_assert_same(const double *a,const double *b){
    if(memcmp(a,b,sizeof(double))){fprintf(stderr,"STATE_REUSE_MISMATCH\n");_exit(115);}
    sc_checks++;
}
static void sc_validate(const double *d,CKTcircuit *c,int off,int dc){
    for(int j=0;j<=10;j++)sc_assert_same(c->CKTstate0+off+j,d+(H2M+j)*H2T);
    sc_assert_same(c->CKTstate0+off+27,d+(H2M+27)*H2T);
    if(!dc)for(int j=11;j<=16;j++)sc_assert_same(c->CKTstate1+off+j,d+(H2M+H2S+j)*H2T);
}
