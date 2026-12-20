#pragma once
// All offsets in elements. W = D^{-1}[B | b] is stored transposed with K contiguous.
struct Node {
 int start,s,m,w,level,left,out,diag,ri,ci,scatter;
};
struct Tile {int node,block;};
struct SolveTask {int out,ci,width,step,target;};
struct Batch {int panels=0,end=0,tiles=0,last=0,begin=0,finish=0;};
struct Context {
 Tile *normJobs,*backJobs;
 SolveTask *packed;
 int *slotRow;
 double *norm;
 int n,nnz,*rp,*col,*source,*p,*q,*diag,*li,*ui,*rows,*cols,*dst,*order,*fail;
 Node *nodes;
 Tile *panels,*tiles;
 double *a,*b,*mat,*left,*out,*x;
};
