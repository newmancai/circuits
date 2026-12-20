/* For a slot that never left this worker, the BSIM cache in HBM
 * already equals the caller's copy. The original model reloads S0,
 * selected S1,S2 and V on every iteration. On migration reacquire the
 * complete mutable state. The constants are private to a (worker,case).
 * First 32 doubles carry the original header. Every returned field is
 * authoritative and keeps its original ABI offset. */
static_assert(H2P==238&&H2M==113&&H2V==20&&H2W==116&&H2T==8&&H2S==29);
__global__ void carry(Plan p,char *input,char *buf){
 const int j=blockIdx.x%p.used,l=(blockIdx.x/p.used)*blockDim.x+threadIdx.x,slot=p.slot[j];
 double *in=page(input,slot),*out=page(buf,slot);
 if(l<32)out[l]=in[l];
 const int stride=blockDim.x*(gridDim.x/p.used);
 if(p.dirty[j])for(int k=l;k<p.pad*H2P;k+=stride)out[32+k]=in[32+k];
 in+=32+p.pad*H2P;out+=32+p.pad*H2P;
 if(!p.same[j]){
    for(int k=l;k<p.pad*H2IN;k+=stride)out[k]=in[k];
 }else{
    const int start=(p.stage&(MODEINITTRAN|MODEINITPRED))?H2M:-1;
    /* In floating steps the host updates 11+1 state variables, 6 history
       terms and 11 old voltages. Use the whole 20 field voltage block. */
    const int width=start>=0?H2IN-H2M:11+1+6+20;
    for(int k=l;k<p.pad*width;k+=stride){
        int block=k/(width*H2T),s=(k/H2T)%width,lane=k%H2T;
        int field=start>=0?s:s<11?s:s==11?27:s<18?H2S+11+s-12:3*H2S+s-18;
        int r=(block*H2IN+H2M+field)*H2T+lane;
        out[r]=in[r];
    }
 }
 double *stamps=out+p.pad*H2IN;
 for(int k=l;k<p.pad*H2OUT;k+=stride)stamps[k]=0.;
}
__global__ void compact_out(Plan p,char *buf,char *host){
 const int j=blockIdx.x%p.used,l=(blockIdx.x/p.used)*blockDim.x+threadIdx.x,slot=p.slot[j];
 double *src=page(buf,slot)+32+p.pad*H2P,*dst=page(host,slot)+32+p.pad*H2P;
 const int stride=blockDim.x*(gridDim.x/p.used);
 const int size=(p.stage&MODEINITTRAN)?H2KEEP:H2M+H2S;
 for(int k=l;k<p.pad*size;k+=stride){
    int h=k+(k/(H2T*size))*H2T*(H2IN-size);
    dst[h]=src[h];
 }
 src+=p.pad*H2IN;dst+=p.pad*H2IN;
 for(int k=l;k<p.pad*43;k+=stride){
    int block=k/(H2T*43),field=k/H2T%43;
    int ix=field<2?field:field<4?field+2:field<8?field+42:field<42?field+48:116;
    int h=(block*H2OUT+ix)*H2T+k%H2T;dst[h]=src[h];
 }
}
