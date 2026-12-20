#pragma once
#include "wire2.h"
enum {NX_BANKS=4,NX_MAX_JOBS=NREQ*NX_BANKS,NX_CHANNEL_MAGIC=NS_MAGIC+2};
/* Fixed-size, page-aligned, per-run mapping shared only by the local clients
   and the service. CPU owns reservation and scheduling. GPU only performs
   acquire/release loads/stores on the request/completion words. */
typedef struct {
    int ask __attribute__((aligned(128)));
    int done __attribute__((aligned(128)));
    int owner __attribute__((aligned(128)));
    int key,card,seq,requested,prefer;
    uint64_t issued;
    /* Use the existing padding before the aligned response. Each bit
       describes a whole row of 16 doubles. same / shifted are disjoint. */
    uint32_t mask[NP/H2T][2][4];
    int status __attribute__((aligned(128)));
    int completed,cache,executed,saved;
    uint64_t cycles[5];
    NsState data __attribute__((aligned(128)));
    NsFinish proof __attribute__((aligned(128)));
    NsLayout device __attribute__((aligned(128)));
} NxSlot;
typedef struct {
    int active __attribute__((aligned(128)));
    int reserved,launched,rounds,rejected,numa;
    uint64_t wait,transfers;
    uint64_t duration,completed;
} NxCard;
typedef struct {
    int gen __attribute__((aligned(64)));
    int phase;
} NxLive;
typedef struct {
    int magic,nslots,cards,stop;
    int capabilities,live_users;
    NxCard gpu[8];
    NxLive live[NX_MAX_JOBS];
    NxSlot slot[NX_MAX_JOBS];
} NxChannel;
