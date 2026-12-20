/* Diagnostic only. Record post-limiter bias bit patterns and actual per-MOS
   fixed inputs, before any batching hypothesis. Unused output lanes 112..114
   are disabled by the model guard. Never read an external waveform. */
static void field_track(const H2Mos* h,const double *fixed,const double *stamps,int dc){
    static FILE *log;
    int cfg[4]={dc,h->CKTmode,h->CKTorder,h->count};
    if(!log){
        char name[60];snprintf(name,sizeof name,"bias_%d.bin",(int)getpid());
        log=fopen(name,"wb");if(!log)exit(118);
        fprintf(stderr,"CASEPACK share_stream=%d\n",(int)getpid());
        int dims[3]={h->count,h->padded,H2P};
        if(fwrite(dims,sizeof(int),3,log)!=3)exit(118);
        for(int k=0;k<h->count;k++){
            const double *p=fixed+H2BASE(k,H2P);
            for(int j=0;j<H2P;j++)if(fwrite(p+j*H2T,sizeof(double),1,log)!=1)exit(118);
        }
    }
    if(fwrite(cfg,sizeof(int),4,log)!=4)exit(118);
    for(int k=0;k<h->padded;k+=H2T){
        const double *v=stamps+k*H2OUT+112*H2T;
        if(fwrite(v,sizeof(double),3*H2T,log)!=3*H2T)exit(118);
    }
}
