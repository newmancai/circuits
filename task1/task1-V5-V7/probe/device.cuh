#pragma once
#include <cuda_runtime.h>
#include <numeric>
#include <climits>
#define ALL 0xffffffffu
// One warp owns one row. Ticket order is a topological order; a warp can
// only wait for an earlier, already claimed ticket. No grid-wide spin barrier.
__device__ __forceinline__ unsigned long long timerNs(){
 unsigned long long t;asm volatile("mov.u64 %0, %%globaltimer;":"=l"(t));return t;
}
struct Buffers {
    unsigned long long *clocks;
    int n,m,*r,*d,*col,*src,*edge,*extra,*p,*q,*forward,*back,*state;
    double *a,*b,*x,*lu,*y;
    int *origin;
    uint2 *bits;
};
__device__ __forceinline__ int acquire(const int *addr){
    int v;asm volatile("ld.acquire.gpu.global.s32 %0, [%1];":"=r"(v):"l"(addr):"memory");return v;
}
__device__ __forceinline__ void publish(int *addr){
    asm volatile("st.release.gpu.global.s32 [%0], %1;"::"l"(addr),"r"(1):"memory");
}
__device__ __forceinline__ void waitFor(int *ptr,int *fail){
    unsigned ctr=0;
    while(!acquire(ptr)){
        if((++ctr&1023)==0){
            if(acquire(fail))return;
            if(ctr>16000000u){atomicCAS(fail,0,-2);return;}
        }
    }
}
__device__ __forceinline__ int ticket(int *counter,int lane){
    int v=lane?0:atomicAdd(counter,1);
    return __shfl_sync(ALL,v,0);
}
__device__ __forceinline__ void addRun(double *dst,const double *src,int count,double mult,int lane){
    for(int i=lane;i<count;i+=32)dst[i]=fma(-mult,src[i],dst[i]);
}
template<bool SEARCH> __global__ void numeric(Buffers g){
    int lane=threadIdx.x&31;
    int *done=g.state+3;
    for(;;){
        int t=ticket(g.state,lane);
        if(t>=g.n)return;
        int i=g.forward[t],lo=g.r[i],end=g.r[i+1],diag=g.d[i];
        unsigned long long start=timerNs(),waiting=0;
        int base=g.origin?g.origin[i]:INT_MIN;
        double mx=0;
        for(int j=lo+lane;j<end;j+=32){
            int u=g.src[j];double a=u<0?0.:g.a[u];
            g.lu[j]=a;mx=fmax(mx,fabs(a));
        }
        for(int s=16;s;s>>=1)mx=fmax(mx,__shfl_xor_sync(ALL,mx,s));
        double inv=mx>0.?1./mx:1.;
        for(int j=lo+lane;j<end;j+=32)g.lu[j]*=inv;
        double rhs=lane?0.:g.b[g.p[i]]*inv;
        __syncwarp();
        for(int j=lo;j<diag;j++){
            int k=g.col[j],u=g.d[k]+1,e=g.r[k+1],z=SEARCH?INT_MIN:g.edge[j];
            double l=g.lu[j];
            if(!lane){auto before=timerNs();waitFor(done+k,g.state+2);waiting+=timerNs()-before;rhs=fma(-l,g.y[k],rhs);}
            __syncwarp();
            if(z>=0){
                addRun(g.lu+z,g.lu+u,e-u,l,lane);
            }else if(z!=INT_MIN){
                int v=-1-z;
                while(u<e){
                    int a=g.extra[v++],len=abs(g.extra[v++]);
                    addRun(g.lu+a,g.lu+u,len,l,lane);u+=len;
                }
            }else if(base!=INT_MIN){
                // Exact local rank of the column in the row's sparsity bitmap.
                for(int a=u+lane;a<e;a+=32){
                    unsigned c=g.col[a];uint2 v=g.bits[base+int(c>>5)];
                    unsigned mask=1u<<(c&31);
                    int dest=int(v.x)+__popc(v.y&(mask-1));
                    if(v.y&mask)g.lu[dest]=fma(-l,g.lu[a],g.lu[dest]);
                    else atomicCAS(g.state+2,0,-5);
                }
            }else{
                for(int a=u+lane;a<e;a+=32){
                    int c=g.col[a],left=j+1,right=end;
                    while(left<right){int mid=(left+right)>>1;
                        if(g.col[mid]<c)left=mid+1;else right=mid;}
                    if(left<end&&g.col[left]==c)g.lu[left]=fma(-l,g.lu[a],g.lu[left]);
                    else atomicCAS(g.state+2,0,-3);
                }
            }
            __syncwarp();
        }
        double pivot=g.lu[diag];
        if(!isfinite(pivot)||fabs(pivot)<=1.e-30){if(!lane)atomicCAS(g.state+2,0,i+1);pivot=1.;}
        if(!lane)g.y[i]=rhs/pivot;
        for(int j=diag+1+lane;j<end;j+=32)g.lu[j]/=pivot;
        __syncwarp();
        if(!lane){g.clocks[i*3]=start;g.clocks[i*3+1]=timerNs();g.clocks[i*3+2]=waiting;publish(done+i);}
    }
}
__global__ void backward(Buffers g){
    int lane=threadIdx.x&31,*done=g.state+3+g.n;
    for(;;){
        int t=ticket(g.state+1,lane);
        if(t>=g.n)return;
        int i=g.back[t];
        double sum=0;
        for(int j=g.d[i]+1+lane;j<g.r[i+1];j+=32){
            int k=g.col[j];waitFor(done+k,g.state+2);sum=fma(g.lu[j],g.y[k],sum);
        }
        for(int s=16;s;s>>=1)sum+=__shfl_down_sync(ALL,sum,s);
        if(!lane){
            double x=g.y[i]-sum;
            if(!isfinite(x))atomicCAS(g.state+2,0,-4);
            g.x[g.q[i]]=g.y[i]=x;publish(done+i);
        }
    }
}
// U dependencies are strictly earlier in this schedule. Narrow consecutive
// levels share one CTA, wide levels use multiple CTAs in the default stream.
__device__ __forceinline__ void solveRow(Buffers g,int i){
    int lane=threadIdx.x&31;
    double sum=0.;
    for(int j=g.d[i]+1+lane;j<g.r[i+1];j+=32)
        sum=fma(g.lu[j],g.y[g.col[j]],sum);
    for(int s=16;s;s>>=1)sum+=__shfl_down_sync(ALL,sum,s);
    if(!lane){
        double x=g.y[i]-sum;
        if(!isfinite(x))atomicCAS(g.state+2,0,-4);
        g.x[g.q[i]]=g.y[i]=x;
    }
}
__global__ void narrowBack(Buffers g,const int *ptr,int lo,int hi){
    for(int level=lo;level<hi;level++){
        for(int k=ptr[level]+(threadIdx.x>>5);k<ptr[level+1];k+=blockDim.x/32)
            solveRow(g,g.back[k]);
        __syncthreads();
    }
}
__global__ void wideBack(Buffers g,int lo,int hi){
    int k=lo+((blockIdx.x*blockDim.x+threadIdx.x)>>5);
    if(k<hi)solveRow(g,g.back[k]);
}
#include "dots.cuh"
struct Device {
    DotData graph{};
    bool scalar=false;
    struct Batch {int blocks,lo,hi;};
    vector<Batch> bands;
    int *boundaries=nullptr;
    Buffers g{};
    vector<void*> allocations;
    bool search=false;
    int blocks=0;
    template<typename T>T *alloc(size_t count,const T* data=nullptr){
        T *buf;OK(cudaMalloc(&buf,(count?count:1)*sizeof(T)));
        allocations.push_back(buf);
        if(data&&count)OK(cudaMemcpy(buf,data,count*sizeof(T),cudaMemcpyHostToDevice));
        return buf;
    }
    int *upload(const vector<int>& v){return alloc(v.size(),v.data());}
    int *schedule(const vector<int>& level){
        vector<int> offset(*max_element(level.begin(),level.end())+2),order(g.n);
        for(int x:level)offset[x+1]++;
        partial_sum(offset.begin(),offset.end(),offset.begin());
        for(int i=0;i<g.n;i++)order[offset[level[i]]++]=i;
        return upload(order);
    }
    void init(int n,int m,const vector<int>& r,const vector<int>& d,const vector<int>& col,const vector<int>& src,
            const vector<int>& edge,const vector<int>& extra,const vector<int>& p,const vector<int>& q,
            const vector<int>& lev,const vector<int>& rev,bool use_search,bool use_dots,bool rankmap,bool levels){
        cudaDeviceProp prop;OK(cudaGetDeviceProperties(&prop,0));require(strstr(prop.name,"H200"),"expected H200");
        blocks=prop.multiProcessorCount*12;g.n=n;g.m=m;search=use_search;
        vector<int> map(col.size());
        int k=0;
        for(int i=0;i<n;i++){for(int j=r[i];j<d[i];j++)map[j]=edge[k++];k++;}
        require(k==edge.size(),"edge length");
        if(rankmap){
            vector<int> origin(n,INT_MIN);
            vector<uint2> bits;
            int active=0;
            for(int i=0;i<n;i++){
                if(find(map.begin()+r[i],map.begin()+d[i],INT_MIN)==map.begin()+d[i])continue;
                int l=col[r[i]]>>5,h=col[r[i+1]-1]>>5;
                // Bound the table to 128 MiB, retain binary search for very widely spaced rows.
                if(h-l+1>8*(r[i+1]-r[i]) || bits.size()+h-l+1>16777216)continue;
                int off=int(bits.size())-l;origin[i]=off;active++;
                bits.resize(off+h+1,make_uint2(0,0));
                for(int j=r[i];j<r[i+1];j++){
                    uint2 &v=bits[off+(col[j]>>5)];
                    if(!v.y)v.x=j;
                    v.y|=1u<<(col[j]&31);
                }
            }
            g.bits=alloc(bits.size(),bits.data());g.origin=upload(origin);
            printf("rank active=%d bytes=%zu\n",active,8*bits.size()+4*origin.size());
        }
        g.clocks=alloc<unsigned long long>(3*n);g.r=upload(r);g.d=upload(d);g.col=upload(col);g.src=upload(src);
        g.edge=upload(map);g.extra=upload(extra);g.p=upload(p);g.q=upload(q);
        g.forward=schedule(lev);g.back=schedule(rev);
        if(levels){
            const int count=*max_element(rev.begin(),rev.end())+1;
            vector<int> ptr(count+1);
            for(int x:rev)ptr[x+1]++;
            partial_sum(ptr.begin(),ptr.end(),ptr.begin());
            boundaries=upload(ptr);
            int narrow=0;
            for(int i=0;i<count;){
                int size=ptr[i+1]-ptr[i];
                if(size>128){bands.push_back({(size+7)/8,ptr[i],ptr[i+1]});i++;}
                else{
                    int from=i;
                    while(i<count && ptr[i+1]-ptr[i]<=128)i++;
                    bands.push_back({0,from,i});narrow+=i-from;
                }
            }
            printf("bands depth=%d narrow_levels=%d launches=%zu\n",count,narrow,bands.size());
        }
        g.state=alloc<int>(3+2*n);g.a=alloc<double>(m);g.b=alloc<double>(n);
        scalar=use_dots;
        g.lu=alloc<double>(col.size()+(scalar?n:0));g.y=alloc<double>(n);g.x=alloc<double>(n);
        if(scalar)graph=compileDots(*this,r,d,col);
        // Keep enough resident workers to release dependent waves on narrow DAGs.
        if(scalar)blocks=min(blocks,max(512,graph.nwave/64));
        printf("device %s blocks=%d plan_address_bytes=%zu\n",prop.name,blocks,4*(map.size()+extra.size()));
    }
    void read(double *x){OK(cudaMemcpy(x,g.x,g.n*8,cudaMemcpyDeviceToHost));}
    void run(const double *a,const double *b,double *x,bool io,cudaEvent_t *ev=nullptr){
        if(io){OK(cudaMemcpy(g.a,a,g.m*8,cudaMemcpyHostToDevice));OK(cudaMemcpy(g.b,b,g.n*8,cudaMemcpyHostToDevice));}
        if(ev)OK(cudaEventRecord(ev[0]));
        OK(cudaMemset(g.state,0,(3+2*g.n)*4));
        if(scalar){
            OK(cudaMemset(graph.ready,0,(graph.nnz+g.n)*4));
            scaling<<<(g.n+3)/4,128>>>(g,graph);
            dots<<<blocks,128>>>(g,graph);
        }else if(search)numeric<true><<<blocks,128>>>(g);else numeric<false><<<blocks,128>>>(g);
        if(ev)OK(cudaEventRecord(ev[1]));
        if(bands.empty())backward<<<blocks,128>>>(g);
        else for(const auto &b:bands){
            if(b.blocks)wideBack<<<b.blocks,256>>>(g,b.lo,b.hi);
            else narrowBack<<<1,256>>>(g,boundaries,b.lo,b.hi);
        }
        OK(cudaGetLastError());
        if(ev)OK(cudaEventRecord(ev[2]));
        if(io)read(x);
        int status=0;OK(cudaMemcpy(&status,g.state+2,4,cudaMemcpyDeviceToHost));
        if(status){fprintf(stderr,"FAIL device_status=%d\n",status);exit(5);}
    }
    void probe(const double *a,const double *b,double *x){
        cudaEvent_t ev[3];
        for(auto &e:ev)OK(cudaEventCreate(&e));
        run(a,b,x,true,ev);
        float f,s;OK(cudaEventElapsedTime(&f,ev[0],ev[1]));OK(cudaEventElapsedTime(&s,ev[1],ev[2]));
        printf("probe factor_forward_ms=%.6f backward_ms=%.6f\n",f,s);
        for(auto &e:ev)OK(cudaEventDestroy(e));
    }
    ~Device(){for(void *p:allocations)cudaFree(p);}
};
