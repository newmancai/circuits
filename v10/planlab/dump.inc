/* One trace entry per KLU layout change. No matrix/solution data. */
static void plan_store(const KFPlan *p){
    static FILE *file;
    if(!file){
        char path[64];snprintf(path,sizeof path,"layout_%d.bin",(int)getpid());
        file=fopen(path,"wb");if(!file)_exit(116);
        fprintf(stderr,"CASEPACK schedule_pid=%d\n",(int)getpid());
    }
    int n=p->n,w=fc_local.words;
    int head[]={0x46504c31,kf_calls,h2tran,w,n,kf_ops};
    int low[KF_N],high[KF_N];
    for(int j=0;j<n;j++){
        low[j]=p->cols[j].len?p->numeric->Lip[j]:0;
        high[j]=p->cols[j].upper?p->numeric->Uip[j]:0;
    }
    if(fwrite(head,4,6,file)!=6||fwrite(fc_local.sig,4,w,file)!=w||
       fwrite(low,4,n,file)!=n||fwrite(high,4,n,file)!=n)_exit(116);
}
