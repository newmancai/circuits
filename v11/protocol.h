#pragma once
#include <stdlib.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <linux/futex.h>
#include <limits.h>
#include "layout.h"
#define MAXCLASS 512
#define MAXLANES 12
#define MAXROWS 24576
#define VNCACHE 32768
typedef struct { double ds,gs,bs; int id,cv; } VKey;
typedef struct {
 int lock,owner;
 VKey key;
 VAnswer answer;
} VEntry;
typedef struct {
 int state,n;
 VKey input[MAXROWS];
 VAnswer output[MAXROWS];
} VSlot;
typedef struct {
 int count,work,quit,alive;
 VClass classes[MAXCLASS];
 VEntry cache[VNCACHE];
 VSlot slot[MAXLANES];
} VShared;
static inline int vread(int *p) {return __atomic_load_n(p,__ATOMIC_ACQUIRE);}
static inline void vwrite(int *p,int v) {__atomic_store_n(p,v,__ATOMIC_RELEASE);}
static inline void vsignal(int *p) {syscall(SYS_futex,p,FUTEX_WAKE,INT_MAX,NULL,NULL,0);}
static inline void vwait(int *p,int v) {
    struct timespec ts={0,100000000};
    syscall(SYS_futex,p,FUTEX_WAIT,v,&ts,NULL,0);
}
static inline double vnow(void) {
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return (double)t.tv_sec+1e-9*t.tv_nsec;
}
static inline VShared *vmap(int fd) {
    if (ftruncate(fd,sizeof(VShared))) abort();
    void *s=mmap(NULL,sizeof(VShared),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if (s==MAP_FAILED) abort();
    return (VShared *)s;
}
