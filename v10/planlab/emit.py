"""Emit a single guarded FP64 specialization for a KLU 1-RHS numeric plan.
The only calibration data are integer permutations, elimination rows and
X/L/U storage offsets. No numeric factor, RHS or voltage is encoded.
"""
from pathlib import Path as P
from collections import defaultdict,Counter
import struct,hashlib,json,sys,itertools
def decode(t):
 b=t['signature'];w=t['w'];at=0
 assert hashlib.sha256(struct.pack('<%di'%len(b),*b)).hexdigest()==t['key']
 def take(n):
  nonlocal at
  assert 0<=n<=len(b)-at
  a=b[at:at+n];at+=n;return a
 n,nz,nb,moff,scale=take(5)
 assert 1<=n<=256 and 0<=nz<=3584 and scale==2
 ap=take(n+1);ai=take(nz);q=take(n);r=take(nb+1);p=take(n);pinv=take(n)
 offp=take(n+1);offi=take(moff)
 assert r[0]==0 and r[-1]==n and ap[-1]==nz and all(i==pinv[j]for i,j in enumerate(p))
 assert sorted(q)==list(range(n)) and len(b)==w+2*n
 assert all(0<=i<n for i in ai)
 cols=[];lower=[];upper=[];space=set()
 for block,(a,e)in enumerate(zip(r,r[1:])):
  assert a<e
  for j in range(a,e):
   k=q[j];input_={}
   for z in range(ap[k],ap[k+1]):
    y=pinv[ai[z]]
    if y<a:continue
    assert y<e and y not in input_
    input_[y]=z
   def segment(shift):
    size=take(1)[0]if e-a>1 else 0
    start=b[shift+j]
    assert 0<=size<e-a and start>=0
    if not size:assert start==0
    address=start+(size+1)//2
    for idx in range(start,address+size):
     assert (block,idx)not in space
     space.add((block,idx))
    mapping=[(a+row,address+v)for v,row in enumerate(take(size))]
    return mapping
   l=segment(w);u=segment(w+n)
   assert all(j<y<e for y,k in l)and all(a<=y<j for y,k in u)
   cols.append((block,input_,l,u))
 assert at==w
 return cols
def grab():
 return json.loads(P('planlab/templates.json').read_text(encoding='utf8'))[0]
def ints(name,x):
 return 'static const int '+name+'[] = {\n  '+',\n  '.join(','.join(map(str,x[i:i+28]))for i in range(0,len(x),28))+'\n};'
def guard(t):
 return r'''
/* This predicate is evaluated whenever a numeric layout is built.
 * fc_plan has already validated block boundaries, sizes and offsets.
 * The no-value key includes CP, CI, permutation, off-diagonal positions,
 * BTF boundaries and every lower/upper index in elimination order. */
static int sp_used,sp_misses,sp_call,sp_match,sp_armed=-1;
static void sp_report(void){
    fprintf(stderr,"CASEPACK schedule_match=%d schedule_miss=%d schedule_exec=%d schedule_ok=%d\n",
            sp_match,sp_misses,sp_call,sp_used);
}
static int sp_probe(const KFPlan *p){
    '''+ints('stamp',t['signature'])+r'''
    const int w=sizeof(stamp)/sizeof(stamp[0])-2*stamp[0];
    if(fc_local.words!=w||memcmp(stamp,fc_local.sig,sizeof(int)*w))return 0;
    for(int j=0;j<p->n;j++){
        if(p->cols[j].len&&p->numeric->Lip[j]!=stamp[w+j])return 0;
        if(p->cols[j].upper&&p->numeric->Uip[j]!=stamp[w+p->n+j])return 0;
    }
    return 1;
}
static int sp_active;
static void sp_setup(KFPlan *p){
    if(sp_armed<0){
        sp_armed=getenv("H2_COMPILE")?atoi(getenv("H2_COMPILE")):0;
        if(sp_armed)atexit(sp_report);
    }
    sp_active=sp_armed&&sp_probe(p);
    if(sp_active)sp_match++;else sp_misses++;
}
'''
def numeric(cols,mode):
 assert mode in ('plain','wide','strip','late')
 out=['__attribute__((target("avx512f,avx512dq,avx2"),noinline,optimize("O3,fp-contract=off")))',
      'static int sp_eliminate(KFPlan *p){',
      '    const double *restrict sc=p->scaled;',
      '    double *restrict diag=p->numeric->Udiag;']
 for block in sorted({b for b,a,l,u in cols if l or u}):
  out.append('    double *restrict b%d=p->numeric->LUbx[%d];'%(block,block))
 def write(s):out.append('    '+s)
 products=0;levels=[0]*len(cols)
 for j,(block,initial,l,u)in enumerate(cols):
  levels[j]=max([1+levels[r] for r,k in u]or[0])
 order=range(len(cols))
 if mode=='wide':order=sorted(order,key=lambda j:(levels[j],j))
 if mode=='strip':order=sorted(order,key=lambda j:(levels[j],-len(cols[j][3]),j))
 if mode=='late':write('int ok=1;')
 for j in order:
  block,initial,l,u=cols[j]
  v={k:'sc[%d]'%i for k,i in initial.items()}
  mem='b%d'%block
  def read(k):return v.get(k,'0.0')
  def var(k,x):
   label='s%d_%d_%d'%(j,k,len(out));v[k]=label
   write('double '+label+'='+x+';')
   return label
  write('/* column %d */'%j)
  for r,ip in u:
   assert cols[r][0]==block
   x=read(r);v.pop(r,None)
   write('%s[%d]=%s;'%(mem,ip,x))
   for s,lp in cols[r][2]:
    var(s,'%s-%s[%d]*%s'%(read(s),mem,lp,x))
    products+=1
  q=read(j);v.pop(j,None)
  write('diag[%d]=%s;'%(j,q))
  if mode=='late':write('ok&=isfinite(%s)&&%s!=0.0;'%(q,q))
  else:write('if(__builtin_expect(!isfinite(%s)||%s==0.,0))return 0;'%(q,q))
  for r,ip in l:
   write('%s[%d]=%s/%s;'%(mem,ip,read(r),q))
   v.pop(r,None)
  assert not v,(j,v)
 write('return ok;'if mode=='late'else 'return 1;')
 out.append('}')
 print('compiled',len(cols),'columns',sum(len(c[2])for c in cols),'lower',sum(len(c[3])for c in cols),'upper',products,'products','levels',len(set(levels)))
 return '\n'.join(out)+'\n'
def build(s,root,mode):
 t=grab();cols=decode(t)
 method=mode.split('+')
 kernel=guard(t)+numeric(cols,method[0])
 (root/'numeric.inc').write_text(kernel)
 def edit(a,b):
  nonlocal s
  assert s.count(a)==1,(a,s.count(a))
  s=s.replace(a,b)
 a='static int kf_setup('
 edit(a,kernel+'\n'+a)
 edit('p->moff=off;p->valid=1;return 1;','p->moff=off;p->valid=1;sp_setup(p);return 1;')
 a='    for(int k=0;k<p->moff;k++)f[k]=scaled[p->off[k]];'
 edit(a,a+'''
    if(sp_active){
        sp_call++;
        int rc=sp_eliminate(p);
        sp_used+=rc;
        return rc;
    }''')
 if 'tri'in method:
  import solve
  s=solve.splice(s,t,cols)
 return s
if __name__=='__main__':
 t=grab();cols=decode(t);print(t['key'])
 print(len(numeric(cols,sys.argv[1]if len(sys.argv)>1 else 'plain')))
