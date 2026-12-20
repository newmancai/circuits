"""Choose between independently built host and sm_90 paths. The matrix name is never consulted."""
from pathlib import Path as P
import os,sys,argparse
def header(path):
    with open(path,'rb') as f:
        h=f.readline().split()
        if len(h)!=5 or h[:4]!=[b'%%MatrixMarket',b'matrix',b'coordinate',b'real'] or h[4] not in [b'symmetric',b'general']:
            raise ValueError("expected real Matrix Market coordinate matrix")
        s=f.readline()
        while s.startswith(b'%'):s=f.readline()
        n,cols,nnz=map(int,s.split())
        if n!=cols or not (0<n<2000000 and 0<nnz<10000000):raise ValueError("invalid dimensions or unsupported size")
        return n,nnz,h[4]==b'symmetric'
def host_rule(n,nnz,sym):
    # Cap the size of the open CPU fast path before symbolic work.
    # Input storage is an upper bound on the expanded number of slots.
    limit=10 if sym else 8 if n<=10000 else 6
    return n<=80000 and nnz*(2 if sym else 1)<=limit*n
def resolve(matrix,backend):
    n,nnz,sym=header(matrix)
    if backend=='auto':backend='cpu' if host_rule(n,nnz,sym) else 'gpu'
    if backend=='cpu' and (n>=90000 or nnz*(2 if sym else 1)>=1300000):
        raise ValueError('CPU mode exceeds the validated envelope')
    return n,backend
def setenv(backend):
    env=dict(os.environ)
    env['OMP_DYNAMIC']='FALSE'
    if backend=='cpu':
        threads=int(env.get('HOST_THREADS',min(len(os.sched_getaffinity(0)),16)))
        if not 1<=threads<=48 or threads>len(os.sched_getaffinity(0)):
            raise ValueError('set HOST_THREADS between 1 and min(available CPU cores,48)')
        env.update(HOST_THREADS=str(threads),OMP_NUM_THREADS=str(threads),OMP_PROC_BIND='close',OMP_PLACES='cores',OMP_WAIT_POLICY='active')
    else:
        # The CUDA initialization thread overlaps a serial ordering front.
        # Do not inherit GNU OpenMP pinning from the host solver.
        for k in ('OMP_PROC_BIND','OMP_PLACES','OMP_WAIT_POLICY','GOMP_CPU_AFFINITY'):env.pop(k,None)
        env.setdefault('FRONT_THREADS','16')
        env['OMP_NUM_THREADS']=env['FRONT_THREADS']
    return env
def command(a,root=P.cwd()):
    n,path=resolve(a.matrix,a.backend)
    env=setenv(path)
    if n>=1000000:env.setdefault('SYMBOLIC_BUDGET','275000000')
    if a.cmd=='solve':
        exe='v10_'+path+'_solve'
        args=[a.matrix,a.rhs,a.output]
    elif path=='cpu':
        exe='v10_host'
        args=[a.matrix,env['HOST_THREADS'],'amd',a.sequence]
    else:
        exe='v10_open' if n<1000000 else 'v10_open_wide'
        args=[a.matrix,'10','auto','0','8','7',a.sequence]
    return path,[str(root/exe)]+list(map(str,args)),env
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    subs=parser.add_subparsers(dest='cmd',required=True)
    for cmd in ('bench','solve'):
        p=subs.add_parser(cmd)
        p.add_argument('matrix')
        p.add_argument('--backend',choices=('cpu','gpu','auto'),default='auto')
        if cmd=='bench':p.add_argument('--sequence',choices=('static','perturb','scaled'),default='static')
        else:
            p.add_argument('rhs')
            p.add_argument('output')
    a=parser.parse_args()
    path,cmd,env=command(a)
    if not P(cmd[0]).is_file():sys.exit('Run bash run.sh build first')
    print('backend='+path,'mode='+a.cmd,flush=True)
    os.execve(cmd[0],cmd,env)
