/* Experimental physical-time proposals after an accepted step only.
   CKTtrunc has already returned the most restrictive device recommendation
   and tested the current step. No event, LTE test or nonlinear test is
   suppressed. Re-integration and retries retain their native controller. */
double nm_lte;
static int nm_mode=-1,nm_streak,nm_moves,nm_tame,nm_points,nm_halted,nm_last_order;
static double nm_previous[121],nm_cap,nm_record,nm_ratio;
static void nm_report(void){
    fprintf(stderr,"NXEXT mesh=%d promoted=%d restrained=%d mesh_points=%d stopped_mesh=%d maxgrowth=%.10g\n",
        nm_mode,nm_moves,nm_tame,nm_points,nm_halted,nm_record);
}
static double nm_propose(CKTcircuit *c,double step){
    if(nm_mode<0){
        nm_mode=ns_retry?0:nt_int("NS_MESH",0);
        if(nm_mode<0||nm_mode>7)exit(109);
        if(nm_mode&&atexit(nm_report))exit(109);
    }
    if(!nm_mode||ns_retry||nt_target>0.||nt_attempt)return step;
    if(!c->CKTkluMODE||!c->CKTmatrix->SMPkluMatrix||c->CKTmatrix->SMPkluMatrix->KLUmatrixN!=126||
       c->CKTnewtrunc||c->CKTintegrateMethod!=TRAPEZOIDAL||!(c->CKTdelta>0.)||
       !isfinite(step)||!isfinite(nm_lte)||!(nm_lte>0.))return step;
    /* The first 121 entries are voltages only for this checked topology.
       Compare successive accepted points, never consecutive Newton iterates. */
    double motion=0.,dt=c->CKTdelta;
    for(int j=0;j<121;j++){
        double x=c->CKTrhs[j+1],y=nm_previous[j];
        if(!isfinite(x))exit(97);
        double tol=c->CKTvoltTol+c->CKTreltol*fmax(fabs(x),fabs(y));
        motion=fmax(motion,fabs(x-y)/tol);nm_previous[j]=x;
    }
    nm_points++;
    int same=nm_last_order==2&&c->CKTorder==2;
    nm_last_order=c->CKTorder;
    double last=nm_cap;nm_cap=nm_lte;
    double before=nm_ratio;nm_ratio=step/dt;
    if(motion<=.125&&same&&nt_noncon==0)nm_streak++;else nm_streak=0;
    if(!same||nm_points<=3||!(last>0.))return step;
    double next=step;
    if((nm_mode&1)&&nm_streak>=2&&step>=1.999*dt&&nm_lte>step){
        /* Only relax the growth cap if both the previous accepted terminal
           movements and the device error functions indicate slack. */
        double limit=fmin(8.,1./sqrt(fmax(motion,1.e-12)));
        double guess=fmin(c->CKTmaxStep,fmin(nm_lte,limit*dt));
        if(guess>step){next=guess;nm_moves++;}
    }
    if((nm_mode&2)&&motion>.125&&step>dt&&last>nm_lte&&nm_lte<2.0*dt){
        /* Extrapolate log of the device limit, damped to half a step.
           A declining limit can predict a retry before it occurs. */
        double factor=sqrt(fmax(.49,nm_lte/last));
        double guess=fmax(dt,step*factor);
        if(guess<next){next=guess;nm_tame++;}
    }
    if((nm_mode&4)&&motion>.125&&before>=1.9&&step<1.5*dt&&step>dt){
        next=dt;nm_halted++;
    }
    nm_record=fmax(nm_record,next/dt);
    return next;
}
