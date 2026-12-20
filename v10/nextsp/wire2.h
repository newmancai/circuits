#pragma once
#include <stdint.h>
#include <stddef.h>
#include "wire.h"
/* No pointer in a job is shared with a CUDA process. Raw rows are the
   unpermuted KLU CSC values followed by the unpermuted one-based RHS[1:]. */
enum {NN=126, NZ=758, NR=NN+NZ, NM=46, NP=48, NC=42, NV=11, NREQ=100};
typedef struct {
    double K[NP*H2P],linear[NR];
    uint16_t offset[NR+1],entry[NM*NC];
    uint8_t node[NP][NV],gmin[NR],type[NN];
    int idx;
} NsLayout;
typedef struct {
    int node[2],pos[4];
    double multiplier,value,charge,current;
} NsCap;
typedef struct {
    NsCap caps[3];
    double source[5];
} NsTransient;
typedef struct {
    H2Mos h;
    double x[NN],D[NP*H2IN];
    double diag;
    int limit,step,seq;
    int flags;
    NsTransient transient;
} NsState;
typedef struct {
    int seq,it,noncon,special;
    double x[NN],raw[NR];
    uint64_t hd,hr;
} NsCheck;
enum {NS_PROPOSE=1,NS_PREFIX=2,NS_FINAL=4,NS_CUT=8,NS_PRED=16};
/* Return the state before the last update and its exact assembled system.
   The host still executes NIconvTest and validates every accepted point. */
typedef struct {
    double oldx[NN],raw[NR],caps[6];
} NsFinish;
enum {NS_START=1001,NS_REF=1002,NS_END=1003,NS_MAGIC=0x131e462c};
#if defined(__CUDACC__)
#define NX_HD __device__ __host__
#else
#define NX_HD
#endif
static inline NX_HD int ns_rd(int r){
    return r<2?r:(r<4?r+2:(r<8?r+42:r+48));
}
static inline NX_HD uint64_t nx_fingerprint(const double *a,int fields,int count){
    uint64_t hash=0;
    for(int j=0;j<count;j++)for(int i=0;i<NM;i++){
        int k=fields==H2OUT?(j==NC?H2W:ns_rd(j)):j;
        union {uint64_t u;double d;} b;
        b.d=a[H2BASE(i,fields)+k*H2T];
        hash=(hash^b.u)*0x9e3779b185ebca87ULL;
    }
    return hash;
}
#undef NX_HD
