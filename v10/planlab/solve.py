"""Generate a matching real single-RHS triangular solver for the AOT plan.
Only one solve, directly after a successfully specialized refactor, is eligible.
The verification build also executes klu_solve and compares every component."""
def data(t):
 b=t['signature'];n,nz,m,nf,scale=b[:5]
 at=5
 def read(n):
  nonlocal at
  a=b[at:at+n];at+=n
  return a
 ap=read(n+1);ai=read(nz);q=read(n);r=read(m+1)
 p=read(n);ip=read(n);op=read(n+1);oi=read(nf)
 return ap,ai,q,r,p,ip,op,oi
def triangular(t,cols):
 ap,ai,q,r,p,ip,op,oi=data(t)
 out=['__attribute__((target("avx512f,avx512dq,avx2"),noinline,optimize("O3,fp-contract=off")))',
  'static void sp_triangular(const KFPlan *p,double *restrict x){',
  '    const double *restrict diag=p->numeric->Udiag,*restrict off=p->numeric->Offx;',
  '    const double *restrict scale=p->numeric->Rs;']
 for b in sorted({b for b,i,l,u in cols if l or u}):
  out.append('    const double *restrict b%d=p->numeric->LUbx[%d];'%(b,b))
 def write(stmt):out.append('    '+stmt)
 for i,y in enumerate(p):write(f'double x{i}=x[{y}]/scale[{i}];')
 for b in range(len(r)-2,-1,-1):
  a,e=r[b:b+2]
  for k in range(a,e):
   for row,idx in cols[k][2]:write(f'x{row}-=b{b}[{idx}]*x{k};')
  for k in range(e-1,a-1,-1):
   write(f'x{k}/=diag[{k}];')
   for row,idx in cols[k][3]:write(f'x{row}-=b{b}[{idx}]*x{k};')
  if b:
   for k in range(a,e):
    for pos in range(op[k],op[k+1]):
     assert 0<=oi[pos]<a
     write(f'x{oi[pos]}-=off[{pos}]*x{k};')
 for k,j in enumerate(q):write(f'x[{j}]=x{k};')
 out.append('}')
 return '\n'.join(out)+'\n'
def splice(s,t,cols):
 def edit(a,b):
  nonlocal s
  assert s.count(a)==1,(a,s.count(a))
  s=s.replace(a,b)
 a='static void kf_clear(void)'
 edit(a,'static int sp_ready,sp_solve_count,sp_solve_checked,sp_tri_mode;\n'+a)
 edit('static void kf_clear(void){kf_p.valid=0;}','static void kf_clear(void){kf_p.valid=0;sp_ready=0;}')
 edit('static void sp_report(void){',r'''static void sp_report(void){
    fprintf(stderr,"CASEPACK schedule_solve=%d schedule_compared=%d\n",sp_solve_count,sp_solve_checked);''')
 a='        sp_armed=getenv("H2_COMPILE")'
 edit(a,'        sp_tri_mode=getenv("H2_TRISOLVE")?atoi(getenv("H2_TRISOLVE")):1;\n'+a)
 a='    if(kf_mode<0){'
 edit(a,'    sp_ready=0;\n'+a)
 edit('        sp_used+=rc;','        sp_used+=rc;\n        sp_ready=rc&&sp_tri_mode;')
 a='static int kf_run(KLUmatrix *a){'
 fn=triangular(t,cols)+r'''
int planlab_apply_one(KLUmatrix *a){
    if(!sp_ready)return 0;
    sp_ready=0;
    const KFPlan *p=&kf_p;
    if(!p->valid||!sp_active||a!=p->matrix||a->KLUmatrixIsComplex||
       p->n!=a->KLUmatrixN||p->numeric!=a->KLUmatrixNumeric||p->symbolic!=a->KLUmatrixSymbolic||
       !a->KLUmatrixCommon||a->KLUmatrixCommon->status!=KLU_OK||!a->KLUmatrixIntermediate)return 0;
    double *x=a->KLUmatrixIntermediate;
    sp_solve_count++;
    if(__builtin_expect(kf_mode==2,0)){
        double tmp[KF_N];
        memcpy(tmp,x,sizeof(double)*p->n);
        sp_triangular(p,tmp);
        if(!klu_solve(p->symbolic,p->numeric,p->n,1,x,a->KLUmatrixCommon)||
           a->KLUmatrixCommon->status!=KLU_OK||memcmp(x,tmp,sizeof(double)*p->n)){
            fprintf(stderr,"Triangular mismatch at solve %d\n",sp_solve_count);
            _exit(112);
        }
        sp_solve_checked++;
    }else{
        sp_triangular(p,x);
        a->KLUmatrixCommon->status=KLU_OK;
    }
    return 1;
}
'''
 edit(a,fn+a)
 a='        hh_begin_solve(Matrix->SMPkluMatrix);\n        ret = klu_solve ('
 edit(a,'''        extern int planlab_apply_one(KLUmatrix*);
        hh_begin_solve(Matrix->SMPkluMatrix);
        if(planlab_apply_one(Matrix->SMPkluMatrix))ret=1;
        else ret = klu_solve (''')
 return s
