#pragma once
#include <cuda_runtime.h>
#include <math.h>
#include "wire2.h"
#include "nxmode.h"
#include "dag.cuh"
enum {NX_THREADS=128,NX_ERR_MATH=1,NX_ERR_NAN=2,NX_ERR_PIVOT=4,NX_STOP=8,NX_ERR_SEED=16};
struct NxTemp {
    double a[NX_SCRATCH],scale[NN],xn[NN];
    int error,proved;
    unsigned long long cy[5];
#if NX_TUNE & 1
    ushort4 ops[NX_ACTIONS];
    uint16_t offset[NR+1],entry[NM*NC];
    uint8_t gmin[NR];
    double linear[NR];
#endif
#if NX_TUNE & 2
    double R[NP*H2OUT];
    NsState state;
    uint8_t node[NP][NV];
#endif
};
struct NxWork {
#if NX_TUNE & 1024
    double echo[NP*H2IN];
#endif
    double R[NP*H2OUT];
    int rounds,rc;
    unsigned long long t[4];
#if NX_TUNE & 128
    NsFinish proof;
    NsState prev;
    int stopped;
#endif
};
static __device__ __forceinline__ double nx_math_error(){
    extern __shared__ double nx_mem[];
    atomicOr(&((NxTemp*)nx_mem)->error,NX_ERR_MATH);
    return 0.;
}
#include "model.cuh"
/* Each destination is owned by one thread. Its nonzero inputs are gathered
   in the exact host device and stamp order, followed by the linear elements.
   SMPluFac adds the continuation gmin later, on actual CSC diagonal slots. */
template<class T>
static __device__ __forceinline__ double nx_assemble(const T *l,const double *R,int i,bool transient){
    double acc=0.;
    const int end=l->offset[i+1];
    for(int j=l->offset[i];j<end;j++){
        const double v=R[l->entry[j]];
        if(v!=0.)acc+=v;
    }
    if(!transient&&l->linear[i]!=0.)acc+=l->linear[i];
    return acc;
}
#if NX_TUNE & 64
/* The terminal currents depend on cancellation in NIintegrate. Re-evaluate
   that subtraction at each Newton iterate, including order-1 restarts. */
static __device__ __forceinline__ void nx_capacitors(const NsState *s,double *a,NsFinish *proof){
    const double g=s->h.ag[0],b=s->h.ag[1];
    #pragma unroll
    for(int k=0;k<3;k++){
        const NsCap &c=s->transient.caps[k];
        int u=c.node[0]-1,v=c.node[1]-1;
        double charge=c.value*(s->x[u]-s->x[v]);
#if NX_TUNE & 512
        if(s->h.CKTmode==0x2001)charge=c.charge;
#endif
        double current=s->h.CKTorder==1?(g*charge+b*c.charge):(-c.current*b+g*(charge-c.charge));
        if(proof){proof->caps[2*k]=charge;proof->caps[2*k+1]=current;}
        double ceq=current-g*charge,geq=g*c.value;
        double y=c.multiplier*geq,i=c.multiplier*ceq;
        a[c.pos[0]]+=y;a[c.pos[1]]+=y;a[c.pos[2]]-=y;a[c.pos[3]]-=y;
        a[NZ+u]-=i;a[NZ+v]+=i;
    }
}
#endif
static __device__ __forceinline__ void nx_factor(NxTemp *sh){
    const int tid=threadIdx.x;
    double *a=sh->a;
    if(tid<NN){
        double v=0.;
        for(int j=nx_rp[tid];j<nx_rp[tid+1];j++)v=fmax(v,fabs(a[nx_ri[j]]));
        if(!(v>0.)||!isfinite(v))atomicOr(&sh->error,NX_ERR_PIVOT);
        sh->scale[tid]=v>0.?v:1.;
    }
    if(!tid)a[NR]=0.;
    __syncthreads();
    for(int i=tid;i<NR;i+=NX_THREADS)a[i]=a[i]/sh->scale[nx_row[i]];
    __syncthreads();
#if NX_TUNE & 256
    nx_schedule(sh);
#else
    #pragma unroll 1
    for(int d=0;d<((NX_TUNE&4)?NX_TAIL:NX_LEVELS);d++){
        int e=nx_levels[d+1];
        for(int k=nx_levels[d]+tid;k<e;k+=NX_THREADS){
#if NX_TUNE & 1
            ushort4 op=sh->ops[k];
#else
            ushort4 op=nx_plan[k];
#endif
            double v=a[op.y],b=a[op.z];
            if(op.w==65535){
                if(b==0.||!isfinite(b))atomicOr(&sh->error,NX_ERR_PIVOT);
                v/=b;
            }else v-=b*a[op.w];
            a[op.x]=v;
            if(!isfinite(v))atomicOr(&sh->error,NX_ERR_NAN);
        }
        __syncthreads();
    }
#if NX_TUNE & 4
    if(tid<32){
        #pragma unroll 1
        for(int d=NX_TAIL;d<NX_LEVELS;d++){
            int k=nx_levels[d]+tid;
            if(k<nx_levels[d+1]){
                ushort4 op=sh->ops[k];
                double v=a[op.y],b=a[op.z];
                if(op.w==65535){
                    if(b==0.||!isfinite(b))atomicOr(&sh->error,NX_ERR_PIVOT);
                    v/=b;
                }else v-=b*a[op.w];
                a[op.x]=v;
                if(!isfinite(v))atomicOr(&sh->error,NX_ERR_NAN);
            }
            __syncwarp();
        }
    }
    __syncthreads();
#endif
#endif
    if(tid<NN)sh->xn[tid]=a[nx_sol[tid]];
    __syncthreads();
}
/* All CTAs are independent circuits. No global barrier, no lockstep across
   different cases or accepted steps. With the proposal protocol the last
   solution and its assembled system are sent to NIiter for a host check. */
template<bool DEBUG,bool PROFILE>
static __device__ __forceinline__ void nx_run(const NsLayout *l,NsState *s,NxWork *w,NsCheck *samples){
    extern __shared__ double nx_mem[];
    NxTemp *sh=(NxTemp*)nx_mem;
    const int tid=threadIdx.x;
#if NX_TUNE & 1
    for(int j=tid;j<NX_ACTIONS;j+=NX_THREADS)sh->ops[j]=nx_plan[j];
    for(int j=tid;j<NR+1;j+=NX_THREADS)sh->offset[j]=l->offset[j];
    for(int j=tid;j<NM*NC;j+=NX_THREADS)sh->entry[j]=l->entry[j];
    for(int j=tid;j<NR;j+=NX_THREADS){sh->linear[j]=l->linear[j];sh->gmin[j]=l->gmin[j];}
    auto stamp=sh;
#else
    auto stamp=l;
#endif
#if NX_TUNE & 2
    NsState *dest=s;
    for(int j=tid;j<(int)(sizeof(NsState)/8);j+=NX_THREADS)((double*)&sh->state)[j]=((double*)s)[j];
    for(int j=tid;j<NP*NV;j+=NX_THREADS)((uint8_t*)sh->node)[j]=((const uint8_t*)l->node)[j];
    s=&sh->state;
    auto nodes=sh->node;
    auto R=sh->R;
    __syncthreads();
#else
    auto nodes=l->node;
    auto R=w->R;
#endif
    const bool pred=(NX_TUNE&512)&&s->h.CKTmode==0x2001&&(s->flags&NS_PRED);
    const bool tr=(NX_TUNE&64)&&(s->h.CKTmode==0x101||pred);
#if NX_TUNE & 128
    const bool propose=!DEBUG&&(s->flags&NS_PROPOSE);
    const bool prefix=!DEBUG&&(s->flags&NS_PREFIX);
    NsFinish *proof=propose?&w->proof:nullptr;
    if(!tid)w->stopped=0;
#else
    NsFinish *proof=nullptr;
#endif
    if(tid==0){
        sh->error=0;w->rounds=0;w->rc=0;
        for(int i=0;i<4;i++)w->t[i]=0;
        if((s->h.CKTmode!=0x120&&s->h.CKTmode!=0x420&&!tr)||s->h.count!=NM||s->h.padded!=NP||s->h.CKTbypass||
           s->limit<1||s->limit>96||s->diag<0.)sh->error=NX_ERR_SEED;
    }
    __syncthreads();
    if(sh->error){if(!tid)w->rc=sh->error;return;}
    const int num=s->limit;
    #pragma unroll 1
    for(int it=0;it<num;it++){
        NsCheck *p=DEBUG?samples+it:nullptr;
#if NX_TUNE & 128
        if(prefix&&it>0){
            for(int k=tid;k<(int)(sizeof(NsState)/8);k+=NX_THREADS)
                ((unsigned long long*)&w->prev)[k]=((const unsigned long long*)s)[k];
            __syncthreads();
        }
#endif
        if(!tid){sh->proved=(pred&&it==0)?1:0;if(PROFILE)sh->cy[0]=clock64();}
        if(tid<NP){
            const int off=tid/H2T*H2T;
            double *d=s->D+H2BASE(tid,H2IN);
            #pragma unroll
            for(int j=0;j<NV;j++){
                const int node=nodes[tid][j];
                d[(H2M+3*H2S+j)*H2T]=node?s->x[node-1]:0.;
            }
#if NX_TUNE & 64
            if(tr)tr_nx_eval(&s->h,l->K+off*H2P,s->D+off*H2IN,R+off*H2OUT,tid%H2T);
            else
#endif
            nx_eval(&s->h,l->K+off*H2P,s->D+off*H2IN,R+off*H2OUT,tid%H2T);
        }
        __syncthreads();
        if(PROFILE&&!tid)sh->cy[1]=clock64();
        if(tid<NM){
            const double v=R[H2BASE(tid,H2OUT)+H2W*H2T];
            if(v>0.)atomicAdd(&sh->proved,(int)v);
            if(!isfinite(v)||v<0.)atomicOr(&sh->error,NX_ERR_NAN);
        }
        for(int j=tid;j<NR;j+=NX_THREADS){
            double v=nx_assemble(stamp,R,j,tr);
            if(DEBUG)p->raw[j]=v;
            if(stamp->gmin[j])v+=s->diag;
            sh->a[j]=v;
            if(!isfinite(v))atomicOr(&sh->error,NX_ERR_NAN);
        }
        __syncthreads();
#if NX_TUNE & 64
        if(tr){
            if(!tid)nx_capacitors(s,sh->a,proof);
            __syncthreads();
            for(int j=tid;j<NR;j+=NX_THREADS){
                double v=j<NR-5?stamp->linear[j]:s->transient.source[j-(NR-5)];
                if(v!=0.)sh->a[j]+=v;
                if(DEBUG)p->raw[j]=sh->a[j];
                if(!isfinite(sh->a[j]))atomicOr(&sh->error,NX_ERR_NAN);
            }
            __syncthreads();
        }
#endif
        if(!tid){
            if(DEBUG)p->noncon=sh->proved;
            if(PROFILE)sh->cy[2]=clock64();
        }
#if NX_TUNE & 128
        if(propose){
            for(int j=tid;j<NR;j+=NX_THREADS)proof->raw[j]=sh->a[j];
            if(tid<NN)proof->oldx[tid]=s->x[tid];
            __syncthreads();
        }
#endif
        nx_factor(sh);
        if(PROFILE&&!tid)sh->cy[3]=clock64();
        if(tid<NN){
            double v=sh->xn[tid],old=s->x[tid];
            const double tol=s->h.CKTreltol*fmax(fabs(v),fabs(old))+
                              (l->type[tid]?s->h.CKTvoltTol:s->h.CKTabstol);
            if(!isfinite(v)||!isfinite(old))atomicOr(&sh->error,NX_ERR_NAN);
            if(fabs(v-old)>tol)atomicAdd(&sh->proved,1);
            s->x[tid]=v;
            if(DEBUG)p->x[tid]=v;
        }
        if(DEBUG&&!tid){
            p->hd=nx_fingerprint(s->D,H2IN,H2IN);
            p->hr=nx_fingerprint(R,H2OUT,NC+1);
            p->it=s->step+it+1;p->seq=s->seq;
        }
        __syncthreads();
        if(!tid){
            if(pred&&!it)s->h.CKTmode=0x101;
            if(!sh->proved)sh->error|=NX_STOP;
            if(DEBUG)p->special=sh->error;
            if(!sh->error)w->rounds++;
            w->rc=sh->error;
            if(PROFILE){
                sh->cy[4]=clock64();
                for(int j=0;j<4;j++)w->t[j]+=sh->cy[j+1]-sh->cy[j];
            }
        }
        __syncthreads();
        if(sh->error)break;
    }
#if NX_TUNE & 128
    if(sh->error==NX_STOP){
        if(propose){
            if(!tid){
                w->rc=0;w->rounds++;s->flags|=NS_FINAL;
            }
        }else if(prefix&&w->rounds){
            for(int k=tid;k<(int)(sizeof(NsState)/8);k+=NX_THREADS)
                ((unsigned long long*)s)[k]=((unsigned long long*)&w->prev)[k];
            __syncthreads();
            if(!tid){
                w->rc=0;w->stopped=1;s->flags|=NS_CUT;
            }
        }
        __syncthreads();
    }
#endif
#if NX_TUNE & 2
    for(int j=tid;j<(int)(sizeof(NsState)/8);j+=NX_THREADS)((double*)dest)[j]=((double*)s)[j];
#endif
}
