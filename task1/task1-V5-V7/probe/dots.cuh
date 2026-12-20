#pragma once
// A task is one scalar factor or one forward solution entry. New IDs 0..nnz-1
// refer to LU entries and nnz..nnz+n-1 to the normalized last column [b].
// A wave contains up to 32 independent short dots or a single cooperative dot.
struct DotData{
    int *row,*offset,*wave,*order,*ready,nnz,nwave;
    int2 *pair;
    double *inv;
};
__global__ void scaling(Buffers g,DotData a){
    int i=(blockIdx.x*blockDim.x+threadIdx.x)>>5;
    if(i>=g.n)return;
    int lane=threadIdx.x&31;
    double m=0.;
    for(int j=g.r[i]+lane;j<g.r[i+1];j+=32){
        int k=g.src[j];if(k>=0)m=fmax(m,fabs(g.a[k]));
    }
    for(int s=16;s;s>>=1)m=fmax(m,__shfl_xor_sync(ALL,m,s));
    if(!lane)a.inv[i]=m>0.?1./m:1.;
}
__device__ __forceinline__ double fetch(Buffers g,DotData a,int k){
    waitFor(a.ready+k,g.state+2);
    return g.lu[k];
}
__device__ __forceinline__ double initial(Buffers g,DotData a,int i,int j){
    if(j>=a.nnz)return g.b[g.p[i]]*a.inv[i];
    int id=g.src[j];return id>=0?g.a[id]*a.inv[i]:0.;
}
__device__ __forceinline__ void storeDot(Buffers g,DotData a,int i,int j,double v){
    const int diag=g.d[i];
    if(j>diag)v/=fetch(g,a,diag);
    if(!isfinite(v)||(j==diag && fabs(v)<=1.e-30)){
        atomicCAS(g.state+2,0,i+1);v=1.;
    }
    g.lu[j]=v;
    if(j>=a.nnz)g.y[i]=v;
    publish(a.ready+j);
}
__global__ void dots(Buffers g,DotData a){
    int lane=threadIdx.x&31;
    for(;;){
        int t=ticket(g.state,lane);if(t>=a.nwave)return;
        int wave=a.wave[t];
        if(wave>=0){
            int j=a.order[wave+lane];
            if(j>=0){
                int i=a.row[j];double val=initial(g,a,i,j);
                int e=a.offset[j+1];
                for(int u=a.offset[j];u<e;u++){
                    int2 p=a.pair[u];
                    double l=fetch(g,a,p.x),r=fetch(g,a,p.y);
                    val=fma(-l,r,val);
                }
                storeDot(g,a,i,j,val);
            }
        }else{
            int j=~wave,i=a.row[j];double x=0.;
            for(int u=a.offset[j]+lane;u<a.offset[j+1];u+=32){
                int2 p=a.pair[u];
                double l=fetch(g,a,p.x),r=fetch(g,a,p.y);
                x=fma(l,r,x);
            }
            for(int s=16;s;s>>=1)x+=__shfl_down_sync(ALL,x,s);
            if(!lane)storeDot(g,a,i,j,initial(g,a,i,j)-x);
        }
        __syncwarp();
    }
}
template<class Allocator>
DotData compileDots(Allocator &a,const vector<int>& r,const vector<int>& d,const vector<int>& col){
    const int n=d.size(),nnz=col.size(),count=nnz+n;
    DotData out{};out.nnz=nnz;
    vector<int> row(count),offset(count+1),pos(n,-1),level(count),cursor;
    vector<int2> pairs;
    for(int pass=0;pass<2;pass++){
        if(pass){
            partial_sum(offset.begin(),offset.end(),offset.begin());
            pairs.resize(offset.back());cursor=offset;
        }
        for(int i=0;i<n;i++){
            for(int j=r[i];j<r[i+1];j++){pos[col[j]]=j;row[j]=i;}
            row[nnz+i]=i;
            auto record=[&](int dest,int left,int right){
                if(!pass)offset[dest+1]++;
                else pairs[cursor[dest]++]=make_int2(left,right);
            };
            for(int j=r[i];j<d[i];j++){
                int k=col[j];
                for(int u=d[k]+1;u<r[k+1];u++){
                    int dest=pos[col[u]];
                    require(dest>j && dest<r[i+1] && col[dest]==col[u],"missing symbolic product target");
                    record(dest,j,u);
                }
                record(nnz+i,j,nnz+k);
            }
        }
    }
    int longest=0;
    for(int i=0;i<n;i++){
        auto rank=[&](int j){
            int dep=j>d[i]?level[d[i]]+1:0;
            for(int u=offset[j];u<offset[j+1];u++){
                int2 p=pairs[u];
                dep=max(dep,1+max(level[p.x],level[p.y]));
            }
            level[j]=dep;longest=max(longest,dep);
        };
        for(int j=r[i];j<r[i+1];j++)rank(j);
        rank(nnz+i);
    }
    vector<vector<int>> buckets(longest+1);
    for(int j=0;j<count;j++)buckets[level[j]].push_back(j);
    vector<int> wave,order;
    int wide=0;
    // Same rank in each wave guarantees that no lane can wait for its own wave.
    for(auto &bucket:buckets){
        for(int j:bucket)if(offset[j+1]-offset[j]>8){wave.push_back(~j);wide++;}
        for(int j:bucket)if(offset[j+1]-offset[j]<=8){
            if(!(order.size()%32))wave.push_back(order.size());
            order.push_back(j);
        }
        while(order.size()%32)order.push_back(-1);
    }
    printf("dots depth=%d wave=%zu wide=%d products=%zu pair_bytes=%zu\n",longest+1,wave.size(),wide,pairs.size(),8*pairs.size());
    out.nwave=wave.size();out.row=a.upload(row);out.offset=a.upload(offset);
    out.wave=a.upload(wave);out.order=a.upload(order);
    out.ready=a.template alloc<int>(count);out.inv=a.template alloc<double>(n);
    out.pair=a.alloc(pairs.size(),pairs.data());
    return out;
}
