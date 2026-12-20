#include <stddef.h>
#include "wire.h"
_Static_assert(H2T==16,"requires the unmodified 16-wide storage layout");
#ifdef TEST
extern void half_vmcheck(double *x,double *y,int logarithm);
void vmcheck(double *x,double *y,int logarithm){
    half_vmcheck(x,y,logarithm);
    half_vmcheck(x+8,y+8,logarithm);
}
#else
#define WRAP(s,t) \
extern void half_##s(const H2Mos*, const double *, double *, double *); \
void t(const H2Mos *h, const double *k, double *d, double *r){ \
    half_##s(h,k,d,r); \
    half_##s(h,k+8,d+8,r+8); \
}
WRAP(batchDC,exactDC)
WRAP(batch8,exactTR)
#endif
