#include <stddef.h>
#include "wire.h"
_Static_assert(H2T==16,"requires 16-lane device layout");
/* All fields have passed the actual per-device bit guard before dispatch.
   Check all signs, including padding, not just the first and last. */
static inline int polarity(const double *restrict k){
    const double *p=k+101*H2T;
    unsigned pos=1,neg=1;
    for(int j=0;j<16;j++){pos&=p[j]==1.;neg&=p[j]==-1.;}
    return (int)pos-(int)neg;
}
#define CALL(t) void t(const H2Mos *h,const double *k,double *d,double *r)
#define MAKE(s,t) \
extern CALL(neg##s);extern CALL(pos##s);extern CALL(general##t); \
CALL(t){int side=polarity(k);if(side<0)neg##s(h,k,d,r);else if(side>0)pos##s(h,k,d,r);else general##t(h,k,d,r);}
MAKE(batch8,exactTR)
MAKE(batchDC,exactDC)
