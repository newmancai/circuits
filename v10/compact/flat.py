"""Remove pivot-level indirection in the parallel head. All matrix values
stay dynamic. The intermediate U and elimination RHS are left unnormalized
until substitution. Diagnostics preserve the branch solver's IR path."""
from pathlib import Path as P
def flatten():
 s=P('compact/stripe.cuh').read_text()
 def sub(a,b):
  nonlocal s
  assert s.count(a)==1,a
  s=s.replace(a,b)
 def replace(a,b,text):
  nonlocal s
  i=s.index(a);j=s.index(b,i)
  s=s[:i]+text+s[j:]
 replace('struct StripeHead','template<int W> __global__ void stripeEnd',r'''struct StripeArrays {
    const int4 *pairs,*back;
    const int *tail;
    int size;
};
__global__ void stripeSubtract(const int4 *list,double *matrix,int *fail,int count){
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=count)return;
    int4 q=list[i];
    double pivot=matrix[q.x],left=matrix[q.y],above=matrix[q.z];
    if(!isfinite(pivot)||fabs(pivot)<=1.e-30){atomicCAS(fail,0,1);return;}
    double update=(left/pivot)*above;
    if(update!=0.)atomicAdd(matrix+q.w,-update);
}
template<int W>__global__ void stripeBack(const int4 *list, Context g,int n){
    int j=blockDim.x*blockIdx.x+threadIdx.x;
    if(j>=n)return;
    int4 t=list[j];
    int lane=threadIdx.x&(W-1);
    double v=t.x<0?0.:g.mat[t.x];
    if(lane&&t.y>=0)v*=-g.x[t.y];
    for(int k=W/2;k;k>>=1)v+=__shfl_down_sync(__activemask(),v,k,W);
    if(!lane){
        double d=g.mat[t.z];
        if(!isfinite(d)||fabs(d)<=1.e-30){atomicCAS(g.fail,0,t.y+1);return;}
        g.x[t.y]=v/d;
    }
}
''')
 sub('vector<int> ptr;', 'vector<int> ptr,fwd,offset,tile;')
 replace('        vector<int4> inst;', '        ptr.resize(top+1);',r'''        vector<int4> inst,bg;
        for(int lv=0;lv<top;lv++){
            int w=4;
            for(int j=ptr[lv];j<ptr[lv+1];j++){
                int k=tasks[j];
                if(up[k].size()>=32||lo[k].size()>64)return;
                while(int(up[k].size())>=w)w*=2;
            }
            tile.push_back(w);
            fwd.push_back(inst.size());offset.push_back(bg.size());
            for(int j=ptr[lv];j<ptr[lv+1];j++){
                int k=tasks[j];
                int start=bg.size();
                bg.resize(start+w,make_int4(-1,-1,0,0));
                bg[start]=make_int4(a.nz+k,a.q[k],diag[k],0);
                for(int b=0;b<int(up[k].size());b++)
                    bg[start+1+b]=make_int4(up[k][b].y,a.q[up[k][b].x],0,0);
                for(int2 lower:lo[k]){
                    int l=lower.x;
                    for(int t=a.rp[l];t<a.rp[l+1];t++)pos[a.col[t]]=t;
                    inst.push_back(make_int4(diag[k],lower.y,a.nz+k,a.nz+l));
                    for(int2 above:up[k]){
                        int dst=pos[above.x];
                        if(dst<a.rp[l]||dst>=a.rp[l+1])return;
                        inst.push_back(make_int4(diag[k],lower.y,above.y,dst));
                    }
                }
            }
        }
        fwd.push_back(inst.size());offset.push_back(bg.size());
''')
 replace('        p={e.put(hh)', '        enabled=true;', '        p={e.put(inst),e.put(bg),e.put(tail),width};\n')
 replace('        for(int j=0;j<k;j++)','        if(g.n!=ptr.back())',r'''        for(int j=0;j<k;j++){
            int sz=fwd[j+1]-fwd[j];
            if(sz)stripeSubtract<<<(sz+127)/128,128,0,s>>>(p.pairs+fwd[j],g.mat,g.fail,sz);
        }
''')
 replace('        for(int j=k-1;j>=0;--j)', '    }\n};',r'''        for(int j=k-1;j>=0;--j){
            int count=offset[j+1]-offset[j],grid=(count+127)/128;
            const int4 *q=p.back+offset[j];
            switch(tile[j]){
                case 4:stripeBack<4><<<grid,128,0,s>>>(q,g,count);break;
                case 8:stripeBack<8><<<grid,128,0,s>>>(q,g,count);break;
                case 16:stripeBack<16><<<grid,128,0,s>>>(q,g,count);break;
                case 32:stripeBack<32><<<grid,128,0,s>>>(q,g,count);break;
            }
        }
''')
 return s.replace('StripeSchedule','ThinSchedule')
