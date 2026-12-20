// Offsets are in doubles, relative to the matching field in slot zero.
// A pack is split on model, stage and order. Each lane keeps its own
// integration coefficients, device history, model parameters and stamps.
extern "C" void mix8(const H2Mos*,const int*,const int*,const int*,const double*,double*,double*,int);
static inline void crossModel(char *base,const Plan &p,int mode,long long *tally){
    static_assert(H2T==8 && MB_BYTES%8==0);
    auto cfg=[&](int j){return (H2Mos*)(base+MB_BYTES*p.slot[j]+MB_OFFSET);};
    double *K=(double*)(base+MB_OFFSET)+32,*D=K+p.pad*H2P,*R=D+p.pad*H2IN;
    for(int m=0;m<2;m++){
        int n=p.cnt[m],start=p.b[m];
        const int full=mode==1?n/8*8:0;
        for(int i=0;i<full;i+=8)for(int j=0;j<p.used;j++){
            int k=start+i,off=p.slot[j]*(MB_BYTES/8);
            batch8(cfg(j),K+off+H2BASE(k,H2P),D+off+H2BASE(k,H2IN),R+off+H2BASE(k,H2OUT));
            tally[0]++;tally[1]+=8;
        }
        n-=full;start+=full;
        for(int i=0;i<n*p.used;i+=8){
            alignas(64) int fk[8]={},fv[8]={},fw[8]={};
            H2Mos c[8];
            int len=min(8,n*p.used-i),head=-1;bool mixed=false;
            for(int t=0;t<len;t++){
                int q=i+t;
                int j=mode==2?q%p.used:q/n;
                int k=start+(mode==2?q/p.used:q%n);
                int off=p.slot[j]*(MB_BYTES/8);
                fk[t]=off+H2BASE(k,H2P);
                fv[t]=off+H2BASE(k,H2IN);
                fw[t]=off+H2BASE(k,H2OUT);
                c[t]=*cfg(j);
                if(!t)head=j;
                else if(head!=j)mixed=true;
            }
            for(int t=len;t<8;t++)c[t]=c[0];
            mix8(c,fk,fv,fw,K,D,R,len);
            tally[0]++;tally[1]+=len;if(mixed){tally[2]++;tally[3]+=len;}
        }
    }
}
