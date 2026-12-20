/* Slot ownership handoff for complete BSIM4v5 transient loads. */
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <time.h>
#include "wire.h"
enum { MB_PAD=64, MB_MAX=64, MB_BATCH=32, MB_BYTES=320*1024, MB_OFFSET=256 };
typedef struct {
    int status,token,slot,sequence;
    int stage,models,begin[2],count[2],type[2];
    uint64_t at;
    int last;
} MBControl;
static inline uint64_t mbclock(void){
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000ULL+t.tv_nsec;
}
