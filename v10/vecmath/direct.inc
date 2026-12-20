// Explicit FMA only at the same sites as the reference libm kernel.
static inline varying double vm_fm(varying double a,varying double b,varying double c){
 return @llvm.fma.v16f64(a,b,c);
}
static inline varying double vm_exp(varying double x){
 if(!all(abs(x)<512.0d)) return raw_exp(x);
 double sh=vm_fm(x,VM_E0,VM_E1);
 double k=sh-VM_E1;
 double r=vm_fm(k,VM_E3,vm_fm(k,VM_E2,x));
 int bin=(int)(intbits(sh)&127ll);
 double c=doublebits(VM_tail[bin]);
 double v=doublebits((int64)((unsigned int64)VM_anchor[bin]+((unsigned int64)intbits(sh)<<45)));
 double a=r*r;
 double lo=vm_fm(a,vm_fm(VM_EX1,r,VM_EX0),r+c);
 double p=vm_fm(a*a,vm_fm(VM_EX3,r,VM_EX2),lo);
 return vm_fm(v,p,v);
}
static inline varying double vm_center(varying double x){
 double u=x-1.0d;
 double a=u*u;
 double b=a*u;
 double p0=vm_fm(a,VM_SH3,vm_fm(u,VM_SH2,VM_SH1));
 double p1=vm_fm(a,VM_SH6,vm_fm(u,VM_SH5,VM_SH4));
 double p2=vm_fm(a,VM_SH9,vm_fm(u,VM_SH8,VM_SH7));
 double q=vm_fm(b,vm_fm(b,vm_fm(b,VM_SH10,p2),p1),p0);
 double sh=u*134217728.0d;
 double t=(u+sh)-sh;
 double tail=u-t;
 double sec=(t*t)*(-0.5d);
 double hi=u+sec;
 double low=vm_fm(tail*(-0.5d),t+u,(u-hi)+sec);
 return vm_fm(b,q,low)+hi;
}
static inline varying double vm_log(varying double x){
 if(!all((x>=VM_L4)&(intbits(x)<0x7ff0000000000000ll)))return raw_log(x);
 double y;
 if((x>=VM_L2)&(x<VM_L3)){
    y=vm_center(x);
 }else{
    int64 off=intbits(x)-0x3fe6000000000000ll;
    int bin=(int)((off>>45)&127ll);
    double mant=doublebits((int64)((unsigned int64)intbits(x)-((unsigned int64)off&0xfff0000000000000ull)));
    double k=(double)(off>>52);
    double r=vm_fm(mant,doublebits(VM_inv[bin]),-1.0d);
    double a=r*r;
    double leading=vm_fm(k,VM_L0,doublebits(VM_base[bin]));
    double hi=leading+r;
    double low=vm_fm(k,VM_L1,(leading-hi)+r);
    double p=vm_fm(a,vm_fm(VM_LN4,r,VM_LN3),vm_fm(r,VM_LN2,VM_LN1));
    y=vm_fm(r*a,p,vm_fm(a,VM_LN0,low))+hi;
 }
 return y;
}
