"""Compile a fixed elimination DAG, including the BTF off-block corrections.
Each arithmetic operation has the same operand order as the host specialization."""
import sys,json,collections,hashlib
from pathlib import Path as P
sys.path.insert(0,str(P('planlab').resolve()))
import emit,solve

def make():
    t=emit.grab()
    cols=emit.decode(t)
    ap,ai,q,r,p,ip,op,oi=solve.data(t)
    assert len(q)==126 and len(ai)==758
    row=[[]for i in p]
    for j,i in enumerate(ai):row[i].append(j)
    ptr=[0];idx=[]
    for a in row:idx+=a;ptr.append(len(idx))
    # raw[0:884] is scaled in place. Slot 884 is +0. Division is
    # encoded by c=65535. Normal operations compute a - b*c.
    depth=[0]*885
    stages=collections.defaultdict(list)
    def action(a,b,c=65535):
        d=max(depth[a],depth[b],depth[c]if c!=65535 else 0)+1
        dest=len(depth);depth.append(d)
        stages[d].append((dest,a,b,c))
        return dest
    x=[758+i for i in p]
    off=[];D=[];f={}
    for j,(bl,initial,l,u)in enumerate(cols):
        v=initial.copy()
        for z in range(ap[q[j]],ap[q[j]+1]):
            if ip[ai[z]]<r[bl]:off.append(z)
        for k,pos in u:
            c=v.pop(k,884)
            f[bl,pos]=c
            for h,z in cols[k][2]:
                v[h]=action(v.get(h,884),f[bl,z],c)
        D.append(v.pop(j,884))
        for h,z in l:f[bl,z]=action(v.pop(h,884),D[-1])
        assert not v
    assert len(off)==len(oi) and len(f)==915
    for bl in range(len(r)-2,-1,-1):
        lo,hi=r[bl:bl+2]
        for j in range(lo,hi):
            for h,z in cols[j][2]:x[h]=action(x[h],f[bl,z],x[j])
        for j in range(hi-1,lo-1,-1):
            x[j]=action(x[j],D[j])
            for h,z in cols[j][3]:x[h]=action(x[h],f[bl,z],x[j])
        for j in range(lo,hi):
            for z in range(op[j],op[j+1]):
                assert ip[ai[off[z]]]==oi[z]
                x[oi[z]]=action(x[oi[z]],off[z],x[j])
    out=[None]*126
    for j,i in enumerate(q):out[i]=x[j]
    assert max(stages)<1024 and len(depth)<65535
    return ptr,idx,ai+list(range(126)),stages,out,len(depth)

def compact(stages,out):
    """Release intermediate slots one barrier after their last consumer."""
    last={i:0 for i in range(885)}
    for d,stage in sorted(stages.items()):
        for v,a,b,c in stage:
            last[v]=d
            for j in (a,b,c):
                if j!=65535:last[j]=d
    for i in out:last[i]=len(stages)+1
    expire=collections.defaultdict(list)
    for t,v in last.items():expire[v+1].append(t)
    loc={k:k for k in range(885)};loc[65535]=65535
    n=885;avail=[];remapped={}
    for d,stage in sorted(stages.items()):
        avail.extend(loc[i]for i in expire[d])
        remapped[d]=[]
        for v,a,b,c in stage:
            if avail:slot=avail.pop()
            else:slot=n;n+=1
            loc[v]=slot
            remapped[d].append((slot,loc[a],loc[b],loc[c]))
    return remapped,[loc[k]for k in out],n
def emit_layers(stages,opt):
    """Specialize the operation kind and exact range at build time.
    Index selection stays runtime data; no numerical factors in the code."""
    start=0
    res=['template<class T> static __device__ __forceinline__ void nx_schedule(T *sh){',
         '  double *a=sh->a; const int tid=threadIdx.x;',
         '  int fault=0;']
    for d in range(1,len(stages)+1):
        ops=sorted(stages[d],key=lambda v:v[-1])
        m=sum(v[3]!=65535 for v in ops)
        for x0,x1,div in [(0,m,False),(m,len(ops),True)]:
            for at in range(x0,x1,128):
                width=min(128,x1-at)
                res.append(('  if(tid<%d)'%width if width<128 else '  ')+'{')
                res.append('    ushort4 op=sh->ops[tid+%d];'% (start+at))
                res.append('    double y=a[op.y],z=a[op.z];')
                if div:
                    res.append('    fault|=(!(fabs(z)>0.)||!isfinite(z))?4:0;')
                    res.append('    double v=y/z;')
                else:res.append('    double v=y-z*a[op.w];')
                res.append('    a[op.x]=v;fault|=!isfinite(v)?2:0;')
                res.append('  }')
        start+=len(ops)
        res.append('  __syncthreads();')
    res.append('  if(fault)atomicOr(&sh->error,fault);')
    res.append('}')
    return '\n'.join(res)

def header(opt=0):
    ptr,idx,ir,stages,out,n=make()
    if opt&1:stages,out,n=compact(stages,out)
    arrays=[]
    def array(name,vals,ctype='unsigned short',prefix='__device__ static const'):
        arrays.append(prefix+' '+ctype+' '+name+'[]={\n'+',\n'.join(','.join(map(str,vals[i:i+18]))for i in range(0,len(vals),18))+'};')
    array('nx_rp',ptr)
    array('nx_ri',idx)
    array('nx_row',ir)
    array('nx_sol',out)
    ready=[0];act=[]
    for d in range(1,len(stages)+1):
        values=sorted(stages[d],key=lambda v:v[-1])
        for m in values:act.append('{'+','.join(map(str,m))+'}')
        ready.append(len(act))
    array('nx_plan',act,'ushort4')
    array('nx_levels',ready,prefix='__device__ __constant__')
    tail=max(k for k,v in stages.items()if len(v)>32)
    arrays.append('enum {NX_SCRATCH=%d, NX_LEVELS=%d, NX_ACTIONS=%d, NX_TAIL=%d};'%(n,len(stages),len(act),tail))
    if opt&256:
        assert opt&1 and not opt&4
        arrays.append(emit_layers(stages,opt))
    print('PLAN slots',n,'actions',len(act),'levels',len(stages),'width_hist',collections.Counter(len(g)for g in stages.values()).most_common(10))
    return '\n'.join(arrays)+'\n'
if __name__=='__main__':
    s=header()
    if len(sys.argv)>1:P(sys.argv[1]).write_text(s,encoding='ascii')
