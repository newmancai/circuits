#pragma once
// Materialize a warp's scatter instructions in the symbolic phase. Indexing
// happens in the host compiler. No floating-point value is copied into the plan.
struct StripeHead {int pivot,begin,count,back;};
struct StripeArrays{
    const StripeHead* h;
    const int4* work;
    const int2* y;
    const int* tail;
    int size;double *normalized;
};
template<bool B> __global__ void stripeWave(StripeArrays p,Context g,int first,int last){
    int lane=threadIdx.x&31,w=first+(threadIdx.x+(blockDim.x*blockIdx.x))/32;
    if(w>=last)return;
    auto a=p.h[w];
    if constexpr(B){
        int2 t=p.y[a.back+lane];
        double v=t.x<0?0.:p.normalized[t.x];
        if(lane&&t.y>=0)v*=-g.x[t.y];
        for(int h=16;h;h>>=1)v+=__shfl_down_sync(0xffffffffu,v,h);
        if(!lane)g.x[t.y]=v;
    }else{
        double pivot=g.mat[a.pivot];
        if(!isfinite(pivot)||fabs(pivot)<=1.e-30){
            if(!lane)atomicCAS(g.fail,0,w+1);
            pivot=1.;
        }
        for(int j=lane;j<a.count;j+=32){
            int4 t=p.work[a.begin+j];
            double v=g.mat[t.x]/pivot;
            if(t.w)p.normalized[t.w-1]=v;
            if(t.z>=0)atomicAdd(g.mat+t.z,-g.mat[t.y]*v);
        }
    }
}
template<int W> __global__ void stripeEnd(StripeArrays p,Context g){
    int lane=threadIdx.x;
    double a[W],b;
    const int *m=p.tail;
    int dst=m[(W+1)*32+lane],rhs=m[W*32+lane];
    b=rhs<0?0.:g.mat[rhs];
    #pragma unroll
    for(int j=0;j<W;j++){
        int here=m[j*32+lane];
        a[j]=here<0?double(j==lane):g.mat[here];
    }
    double d=1.;
    int bad=0;
    #pragma unroll
    for(int k=0;k<W;k++){
        double v=__shfl_sync(0xffffffffu,a[k],k);
        if(!isfinite(v)||fabs(v)<=1.e-30){bad=1;v=1.;}
        if(k==lane)d=v;
        double r=a[k]/v;
        #pragma unroll
        for(int j=k+1;j<W;j++){
            double up=__shfl_sync(0xffffffffu,a[j],k);
            if(lane>k)a[j]=fma(-r,up,a[j]);
        }
        double u=__shfl_sync(0xffffffffu,b,k);
        if(lane>k)b=fma(-r,u,b);
    }
    #pragma unroll
    for(int k=W-1;k>=0;k--){
        double u=__shfl_sync(0xffffffffu,b/d,k);
        if(lane<k)b=fma(-a[k],u,b);
    }
    if(bad&&!lane)atomicCAS(g.fail,0,g.n);
    if(dst>=0)g.x[dst]=b/d;
}
struct StripeSchedule{
    StripeArrays p{};
    bool enabled=false;
    vector<int> ptr;
    template<class E>void setup(E&e,const Plan&a){
        if(!tune("THIN",1)||!e.guard||e.dc||!e.segments||e.forceIr||tune("PEERS",1)>1||
           a.n>16384||a.nz>240000||a.work>1500000||a.denseBase<a.n)return;
        const int n=a.n;
        int width=tune("TAIL_WIDTH",24);
        require(width==0||width==8||width==16||width==24||width==32,"TAIL_WIDTH");
        vector<int> level(n),diag(n,-1),pos(n,-1);
        vector<vector<int2>> lo(n),up(n);
        for(int i=0;i<n;i++){
            for(int t=a.rp[i];t<a.rp[i+1];t++){
                int j=a.col[t];
                if(i==j)diag[i]=t;
                if(i>j){lo[j].push_back(make_int2(i,t));level[i]=max(level[i],level[j]+1);}
                if(i<j)up[i].push_back(make_int2(j,t));
            }
            if(diag[i]<0)return;
            for(int2 u:up[i])level[u.x]=max(level[u.x],level[i]+1);
        }
        int depth=1+*max_element(level.begin(),level.end());
        if(depth>96)return;
        vector<int> tasks,inv(n,-1),tail((width+2)*32,-1);
        for(int li=0;li<depth;li++){
            ptr.push_back(tasks.size());
            for(int i=0;i<n;i++)if(level[i]==li)tasks.push_back(i);
        }
        ptr.push_back(n);
        int top=depth;
        while(top>0&&n-ptr[top-1]<=width)top--;
        for(int j=ptr[top];j<n;j++)inv[tasks[j]]=j-ptr[top];
        for(int j=ptr[top];j<n;j++){
            int i=tasks[j],lane=inv[i];
            tail[(width+1)*32+lane]=a.q[i];tail[width*32+lane]=a.nz+i;
            for(int t=a.rp[i];t<a.rp[i+1];t++){
                int b=inv[a.col[t]];
                if(b>=0)tail[b*32+lane]=t;
            }
        }
        vector<int4> inst;
        vector<int2> bg;
        vector<StripeHead> hh;
        for(int j=0;j<ptr[top];j++){
            int k=tasks[j];
            // The RHS is the first column. Each following row is a
            // rank-1 update. All targets are strictly downstream.
            if(up[k].size()>=32||lo[k].size()>64)return;
            int begin=inst.size(),start=bg.size();
            bg.resize(start+32,make_int2(-1,-1));
            bg[start]=make_int2(a.nz+k,a.q[k]);
            for(int b=0;b<int(up[k].size());b++)bg[start+b+1]=make_int2(up[k][b].y,a.q[up[k][b].x]);
            for(int u=0;u<max(1,int(lo[k].size()));u++){
                int l=lo[k].empty()?-1:lo[k][u].x;
                if(l>=0)for(int t=a.rp[l];t<a.rp[l+1];t++)pos[a.col[t]]=t;
                for(int b=0;b<=int(up[k].size());b++){
                    int src=bg[start+b].x;
                    int dst=l<0?-1:b==0?a.nz+l:pos[up[k][b-1].x];
                    if(l>=0&&b&&(dst<a.rp[l]||dst>=a.rp[l+1]))return;
                    // Only the first row writes. Store normalized rows in a
                    // separate array so later warp iterations see the input.
                    inst.push_back(make_int4(src,l<0?0:lo[k][u].y,dst,u?0:src+1));
                }
            }
            hh.push_back({diag[k],begin,int(inst.size()-begin),start});
        }
        ptr.resize(top+1);
        p={e.put(hh),e.put(inst),e.put(bg),e.put(tail),width,e.template alloc<double>(a.nz+n)};
        enabled=true;
        printf("stripe depth=%d launchLevels=%d registers=%d tail=%d work=%zu\n",depth,top,width,n-ptr.back(),inst.size());
    }
    void run(Context g,cudaStream_t s,cudaEvent_t *ev){
        int k=ptr.size()-1;
        for(int j=0;j<k;j++)
            stripeWave<false><<<(ptr[j+1]-ptr[j]+3)/4,128,0,s>>>(p,g,ptr[j],ptr[j+1]);
        if(g.n!=ptr.back()){
            if(p.size==32)stripeEnd<32><<<1,32,0,s>>>(p,g);
            if(p.size==24)stripeEnd<24><<<1,32,0,s>>>(p,g);
            if(p.size==16)stripeEnd<16><<<1,32,0,s>>>(p,g);
            if(p.size==8)stripeEnd<8><<<1,32,0,s>>>(p,g);
        }
        if(ev)OK(cudaEventRecord(ev[2],s));
        for(int j=k-1;j>=0;--j)
            stripeWave<true><<<(ptr[j+1]-ptr[j]+3)/4,128,0,s>>>(p,g,ptr[j],ptr[j+1]);
    }
};
