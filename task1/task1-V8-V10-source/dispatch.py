"""Dry routing is unmeasured. All numerical setup and per-input work stay inside binary timers."""
from pathlib import Path
import os,sys
def use_host(n,stored,sym):
    return n<=80000 and (2 if sym else 1)*stored<=12*n
def route(file):
    with open(file,'rb') as f:
        hdr=f.readline().lower().split()
        if len(hdr)!=5 or hdr[:4]!=[b'%%matrixmarket',b'matrix',b'coordinate',b'real'] or hdr[4] not in (b'general',b'symmetric'):
            raise ValueError("expected Matrix Market real coordinate, general or symmetric")
        line=f.readline()
        while line.startswith(b'%'):line=f.readline()
        n,nc,stored=map(int,line.split())
        if n!=nc or not (0<n<2000000 and 0<stored<10000000):raise ValueError("matrix exceeds parser bounds")
        return 'cpu' if use_host(n,stored,hdr[4]==b'symmetric') else 'gpu'
def command(file,seq,host='./v10_host',gpu='./v10_open',request='auto'):
    assert request in ('auto','cpu','gpu') and seq in ('static','scaled','perturb')
    selected=route(file) if request=='auto' else request
    if selected=='cpu':return [str(host),str(file),os.getenv('HOST_THREADS','16'),'amd',seq]
    return [str(gpu),str(file),'10','auto','0','8','7',seq]
if __name__=='__main__':
    if not 2<=len(sys.argv)<=4:raise SystemExit('python3 dispatch.py matrix.mtx [static|perturb|scaled] [auto|gpu|cpu]')
    f,seq,policy=(sys.argv[1:]+['static','auto'][len(sys.argv)-2:])
    args=command(f,seq,request=policy)
    print('running',*args,flush=True)
    os.environ.update(OMP_DYNAMIC='FALSE',OMP_PLACES='cores',OMP_WAIT_POLICY='active')
    if args[0].endswith('host'):os.environ.update(OMP_PROC_BIND='close',OMP_NUM_THREADS=args[2])
    os.execv(args[0],args)
