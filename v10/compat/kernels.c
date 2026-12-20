/* Double-precision AVX-512 exp/log for the BSIM4.5 vector projection.
   Uses the MIT-licensed Arm v24.05 data files in arm/ (unmodified).
   Match the order of arithmetic of x86_64 FMA libm including the split
   near one. No replacement of the libc symbols. Outside the fast intervals
   lane values go to scalar libm. Tests cover the entire live workload. */
#include <immintrin.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdio.h>
#include <math.h>
#include "arm/math_config.h"
typedef __m512d Vec;
typedef __m512i Int;
#define D(x) _mm512_set1_pd(x)
#define I(x) _mm512_set1_epi64(x)
#define F(a,b,c) _mm512_fmadd_pd(a,b,c)
#define VI(x) _mm512_castpd_si512(x)
#define IV(x) _mm512_castsi512_pd(x)
#define LT(a,b) _mm512_cmp_pd_mask(a,b,_CMP_LT_OQ)
#define GE(a,b) _mm512_cmp_pd_mask(a,b,_CMP_GE_OQ)
#define VEC_OK(mask,x,otherwise) _mm512_mask_mov_pd(D(otherwise),mask,x)
_Static_assert(EXP_TABLE_BITS==7 && EXP_POLY_ORDER==5 && LOG_TABLE_BITS==7 && LOG_POLY_ORDER==6 && LOG_POLY1_ORDER==12,"bad tables");
static inline Vec restore_rare(Vec y,Vec x,unsigned m,int fn){
    if(__builtin_expect(!m,1))return y;
    double a[8],b[8];_mm512_storeu_pd(a,x);_mm512_storeu_pd(b,y);
    do{int j=__builtin_ctz(m);m&=m-1;b[j]=fn?log(a[j]):exp(a[j]);}while(m);
    return _mm512_loadu_pd(b);
}
static inline Vec exp8(Vec raw){
    const struct exp_data *e=&__exp_data;
    const double *c=e->poly;
    unsigned valid=LT(_mm512_abs_pd(raw),D(512.));
    Vec x=VEC_OK(valid,raw,0.);
#ifdef SEPARATE_SHIFT
    Vec shifted=x*D(e->invln2N)+D(e->shift);
#else
    Vec shifted=F(x,D(e->invln2N),D(e->shift));
#endif
    Vec k=shifted-D(e->shift);
    Vec r=F(k,D(e->negln2loN),F(k,D(e->negln2hiN),x));
    Int bin=_mm512_slli_epi64(VI(shifted)&I(127),1);
    Vec correction=IV(_mm512_i64gather_epi64(bin,e->tab,8));
    Int anchor=_mm512_i64gather_epi64(bin,e->tab+1,8);
    Vec scale=IV(_mm512_add_epi64(anchor,_mm512_slli_epi64(VI(shifted),45)));
    Vec a=r*r;
    Vec lo=F(a,F(D(c[1]),r,D(c[0])),r+correction);
    Vec p=F(a*a,F(D(c[3]),r,D(c[2])),lo);
    Vec y=F(scale,p,scale);
    return restore_rare(y,raw,valid^255u,0);
}
static inline Vec near_one(Vec x){
    const double *c=__log_data.poly1;
    Vec u=x-D(1.),a=u*u,b=a*u;
    Vec p0=F(a,D(c[3]),F(u,D(c[2]),D(c[1])));
    Vec p1=F(a,D(c[6]),F(u,D(c[5]),D(c[4])));
    Vec p2=F(a,D(c[9]),F(u,D(c[8]),D(c[7])));
    Vec q=F(b,F(b,F(b,D(c[10]),p2),p1),p0);
    Vec sh=u*D(0x1p27);
    Vec t=(u+sh)-sh,tail=u-t;
    Vec second=(t*t)*D(-.5);
    Vec hi=u+second;
    Vec low=F(tail*D(-.5),t+u,(u-hi)+second);
    return F(b,q,low)+hi;
}
static inline Vec log8(Vec raw){
    const struct log_data *e=&__log_data;
    const double *c=e->poly;
    unsigned valid=GE(raw,D(0x1p-1022)) & LT(raw,D(INFINITY));
    Vec x=VEC_OK(valid,raw,1.);
    unsigned easy=GE(x,D(1.-0x1p-4)) & LT(x,D(1.+0x1.09p-4));
    Vec y=D(0.);
    if(easy!=255){
        Int off=_mm512_sub_epi64(VI(x),I(0x3fe6000000000000ull));
        Int bin=_mm512_srli_epi64(off,44)&I(254);
        Vec mant=IV(_mm512_sub_epi64(VI(x),off&I(0xfff0000000000000ull)));
        Vec k=_mm512_cvtepi64_pd(_mm512_srai_epi64(off,52));
        Vec inv=_mm512_i64gather_pd(bin,&e->tab[0].invc,8);
        Vec base=_mm512_i64gather_pd(bin,&e->tab[0].logc,8);
        Vec r=F(mant,inv,D(-1.)),a=r*r;
        Vec leading=F(k,D(e->ln2hi),base),hi=leading+r;
        Vec low=F(k,D(e->ln2lo),(leading-hi)+r);
        Vec P=F(a,F(D(c[4]),r,D(c[3])),F(r,D(c[2]),D(c[1])));
        y=F(r*a,P,F(a,D(c[0]),low))+hi;
    }
    if(easy){
        Vec special=near_one(VEC_OK(easy,x,1.));
        y=_mm512_mask_mov_pd(y,easy,special);
    }
    return restore_rare(y,raw,valid^255u,1);
}
#ifndef H2_MATH_TEST
static long long compared[2],different[2];
static int watch=-1;
static void report_match(void){
    fprintf(stderr,"CASEPACK exp_items=%lld log_items=%lld exp_diff=%lld log_diff=%lld\n",compared[0],compared[1],different[0],different[1]);
}
static inline void evaluate(double *a,int fn){
    if(__builtin_expect(watch<0,0)){
        watch=getenv("H2_VERIFY_MATH")!=NULL;
        if(watch)atexit(report_match);
    }
    Vec x=_mm512_loadu_pd(a),y=_mm512_loadu_pd(a+8);
    Vec u=fn?log8(x):exp8(x),v=fn?log8(y):exp8(y);
    if(__builtin_expect(!!watch,0)){
        double test[16];
        _mm512_storeu_pd(test,u);_mm512_storeu_pd(test+8,v);
        compared[fn]+=16;
        for(int i=0;i<16;i++){
            double r=fn?log(a[i]):exp(a[i]);
            if(memcmp(&r,&test[i],8)!=0){
                if(!different[fn])fprintf(stderr,"MATH difference %d %a %a %a\n",fn,a[i],test[i],r);
                different[fn]++;
            }
            a[i]=r;
        }
    }else{
        _mm512_storeu_pd(a,u);_mm512_storeu_pd(a+8,v);
    }
}
void aligned_exp16(double *x){evaluate(x,0);}
void aligned_log16(double *x){evaluate(x,1);}
static inline void half_group(double *a,int fn){
    if(__builtin_expect(watch<0,0)){
        watch=getenv("H2_VERIFY_MATH")!=NULL;
        if(watch)atexit(report_match);
    }
    Vec v=_mm512_loadu_pd(a);
    Vec y=fn?log8(v):exp8(v);
    if(__builtin_expect(!!watch,0)){
        double test[8];
        _mm512_storeu_pd(test,y);
        compared[fn]+=8;
        for(int i=0;i<8;i++){
            double r=fn?log(a[i]):exp(a[i]);
            if(memcmp(&r,&test[i],8)!=0)different[fn]++;
            a[i]=r;
        }
    }else _mm512_storeu_pd(a,y);
}
void aligned_exp8(double *x){half_group(x,0);}
void aligned_log8(double *x){half_group(x,1);}
#else
static uint64_t state=3456456363517ull;
static double next_fraction(void){
    state^=state<<13;state^=state>>7;state^=state<<17;
    return (state>>11)*0x1p-53;
}
int main(void){
    int fail=0;
    for(int what=0;what<6;what++){
        int n=0,mismatch=0;
        for(int t=0;t<262144;t++){
            double a[8],c[8];
            int l=what>=3;
            for(int j=0;j<8;j++){
                double u=next_fraction();
                switch(what){
                case 0:a[j]=(u-.5)*70;break;
                case 1:a[j]=(u-.5)*1450;break;
                case 2:a[j]=((int)(u*200000)-100000+.5)*0x1.62e42fefa39efp-8;break;
                case 3:a[j]=ldexp(1.+u,(int)(next_fraction()*2039)-1020);break;
                case 4:a[j]=1.+(u-.5)*.14;break;
                default:a[j]=1.+ldexp(u-.5,-(int)(next_fraction()*60));break;
                }
            }
            Vec x=_mm512_loadu_pd(a);
            _mm512_storeu_pd(c,l?log8(x):exp8(x));
            for(int j=0;j<8;j++){
                double z=l?log(a[j]):exp(a[j]);n++;
                if(memcmp(&z,&c[j],8)) {
                    mismatch++;if(mismatch<3)printf("diff x=%a scalar=%a vec=%a\n",a[j],z,c[j]);
                }
            }
        }
        printf("%d compared=%d mismatch=%d\n",what,n,mismatch);fail|=!!mismatch;
    }
    return fail;
}
#endif
