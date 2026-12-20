#pragma once
// A band covers consecutive complete levels of the upper triangular DAG.
// Its boundary product against solved later levels is parallel. In-band
// updates are distributed by output row and use a single shared copy of x.
struct SegmentTile {int first;unsigned mask;};
struct SegmentRow {int first,count,start,width,target,rhs;};
struct Segment {
    int top,bottom,node,nt,job,nj,cell;
};
struct SegmentPlan {
    vector<Segment> bins;
    vector<int> columns,order;
    vector<SegmentRow> rows;
    vector<SegmentTile> cells;
    void build(Plan&p,int cap,int levels,int maxBands,int target){
        int top=int(p.batches.size())-1,n=p.n;
        vector<int> mark(n,-1);
        require(cap>0&&cap<=64&&levels>0&&maxBands>=1,"segmentation arguments");
        while(top>=0&&int(bins.size())<maxBands){
            int k=top,nt=0;
            for(;k>=0;k--){
                auto b=p.batches[k];
                if(nt+b.finish-b.begin>cap)break;
                nt+=b.finish-b.begin;
            }
            if(top-k<levels)break;
            int cnt=0;
            for(int l=top;l>k;l--)for(int i=p.batches[l].begin;i<p.batches[l].finish;i++)cnt+=p.nodes[p.order[i]].s;
            // Do not serialize a deep but extremely irregular sparse prefix.
            if(nt>target*(top-k)||cnt<nt*2)break;
            Segment s{top,k+1,int(order.size()),nt,int(rows.size()),0,int(cells.size())};
            cells.resize(cells.size()+nt*nt,{0,0});
            for(int l=top;l>k;l--){
                auto b=p.batches[l];
                for(int i=b.begin;i<b.finish;i++){
                    int idx=p.order[i];const Node&z=p.nodes[idx];
                    int id=int(order.size())-s.node;order.push_back(idx);
                    for(int u=0;u<z.s;u++)mark[z.start+u]=id*16+u;
                }
            }
            int cross=0,inside=0;
            for(int i=0;i<nt;i++){
                auto&z=p.nodes[order[s.node+i]];
                int w=z.s==1?1:16;
                int start=int(columns.size());
                for(int j=0;j<z.w-1;j++){
                    int col=p.cols[z.ci+j];
                    int dep=mark[col];
                    if(dep<0){columns.push_back(j);cross++;continue;}
                    int block=dep>>4,bit=dep&15;
                    require(block<i,"segment DAG");
                    auto&t=cells[s.cell+block*nt+i];
                    int addr=z.out+j*w;
                    if(t.mask==0)t.first=addr;
                    else require(t.first+__builtin_popcount(t.mask)*w==addr&&t.mask<(1u<<bit),"compact segment tile");
                    t.mask|=1u<<bit;inside++;
                }
                if(top!=int(p.batches.size())-1){
                    for(int d=0;d<z.s;d++)rows.push_back({start,int(columns.size())-start,z.out+d,w,p.q[z.start+d],z.ci});
                }
            }
            if(top==int(p.batches.size())-1)require(cross==0,"terminal dependency");
            for(int i=0;i<nt;i++){
                auto&z=p.nodes[order[s.node+i]];
                for(int u=0;u<z.s;u++)mark[z.start+u]=-1;
            }
            s.nj=int(rows.size())-s.job;bins.push_back(s);
            printf("segment top=%d bottom=%d nodes=%d rows=%d inner=%d outer=%d\n",top,s.bottom,nt,cnt,inside,cross);
            top=k;
        }
        printf("segments count=%zu levels=%d fringe=%zu\n",bins.size(),int(p.batches.size())-top-1,columns.size());
    }
};
struct SegmentContext {
    int *columns,*order;SegmentRow *rows;SegmentTile *cells;
};
__global__ void fringeProduct(Context g,SegmentContext w,Segment s,double *sum){
    TRACK_CTA();
    int row=(blockIdx.x*blockDim.x+threadIdx.x)>>5,lane=threadIdx.x&31;
    if(row>=s.nj)return;
    SegmentRow a=w.rows[s.job+row];
    double v=0.;
    #pragma unroll 4
    for(int b=lane;b<a.count;b+=32){
        int j=w.columns[a.first+b];
        v=fma(g.out[a.start+j*a.width],g.x[g.cols[a.rhs+j]],v);
    }
    #pragma unroll
    for(int i=16;i;i>>=1)v+=__shfl_down_sync(FULL,v,i);
    if(!lane)sum[a.target]=v;
}
template<bool FAST>
__global__ void __launch_bounds__(1024) segmentBack(Context g,SegmentContext w,Segment s,const double *sum){
    TRACK_CTA();
    __shared__ double solved[1024];
    int idx=threadIdx.x>>4,lane=threadIdx.x&15;
    Node z{};
    if(idx<s.nt)z=g.nodes[w.order[s.node+idx]];
    int stride=z.s==1?1:16;
    bool own=idx<s.nt&&lane<z.s;
    int target=own?g.q[z.start+lane]:0;
    double v=own?g.out[z.out+(z.w-1)*stride+lane]:0.;
    if(own&&s.nj)v-=sum[target];
    #pragma unroll 1
    for(int k=0;k<s.nt;k++){
        SegmentTile t{0,0};
        if(own&&k<idx)t=w.cells[s.cell+k*s.nt+idx];
        if(idx==k){
            solved[k*16+lane]=v;
            if(own){
                if(!isfinite(v))atomicCAS(g.fail,0,-1);
                g.x[target]=v;
            }
        }
        double a[16];
        if(FAST&&t.mask==65535&&stride==16){
            #pragma unroll
            for(int i=0;i<16;i++)a[i]=g.out[t.first+lane+i*16];
        }else if(t.mask){
            #pragma unroll
            for(int i=0;i<16;i++){
                int addr=t.first+lane+stride*__popc(t.mask&((1u<<i)-1));
                a[i]=(t.mask&(1u<<i))?g.out[addr]:0.;
            }
        }
        __syncthreads();
        if(t.mask){
            #pragma unroll
            for(int i=0;i<16;i++)v=fma(-a[i],solved[16*k+i],v);
        }
    }
}
