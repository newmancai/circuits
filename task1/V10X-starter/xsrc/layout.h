#pragma once
// All offsets in elements. W = D^{-1}[B | b] is stored transposed with K contiguous.
struct Node {
 int start,s,m,w,level,left,out,diag,ri,ci,scatter;
};
// Small plans keep literal offsets. -1 is the rectangular suffix. Large
// overflow regions use aligned 128-byte segments without enlarging Node.
#if defined(__CUDACC__)
__host__ __device__
#endif
static inline size_t mapBase(int offset){
 return offset>=0?size_t(offset):size_t(-(offset+2))<<5;
}
struct Tile {int node,block;};
struct SolveTask {int out,ci,width,step,target;};
struct Batch {int panels=0,end=0,tiles=0,last=0,begin=0,finish=0;};
struct Context {
#ifdef TRACE_SM
 unsigned *bins;
#endif
 int *mapCols;
 Tile *normJobs,*backJobs;
 SolveTask *packed;
 int *slotRow;
 double *norm;
 int n,nnz,*rp,*col,*source,*p,*q,*diag,*li,*ui,*rows,*cols,*dst,*order,*fail;
 Node *nodes;
 Tile *panels,*tiles;
 double *a,*b,*mat,*left,*out,*x;
};
