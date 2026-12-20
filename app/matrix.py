"""No generated RHS. Check every solution before publishing it."""
import os,math,subprocess,re

def prepare(src,dst):
    with src.open('rb') as f:
        header=f.readline(4096).strip().lower()
    if header.startswith(b'%%matrixmarket'):return src
    values=[]
    for i,line in enumerate(src.read_text().splitlines(),1):
        if not line.strip():continue
        if len(line.split())!=1:raise ValueError(f'Expected one RHS value at line {i}')
        v=float(line)
        if not math.isfinite(v):raise ValueError('RHS must be finite')
        values.append(v)
    if not values:raise ValueError('empty right hand side')
    with dst.open('w') as f:
        f.write(f'%%MatrixMarket matrix array real general\n{len(values)} 1\n')
        for v in values:f.write(f'{v:.17g}\n')
    return dst

def solve(root,matrix,rhs,tmp,note):
    b=prepare(rhs,tmp/'rhs.mtx')
    out=tmp/'solution.mtx'
    d=root/'work/bin'
    if not all((d/x).is_file() for x in ('klu','verify')):
        raise RuntimeError('please run spicex install first')
    args=[matrix,b,out]
    env=dict(os.environ,FRONT_THREADS=str(min(len(os.sched_getaffinity(0)),16)),OPENBLAS_NUM_THREADS='1',
             OMP_NUM_THREADS=str(min(len(os.sched_getaffinity(0)),16)))
    def invoke(name,extra=()):
        proc=subprocess.run([d/name,*args,*extra],env=env,cwd=tmp,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if name!='x2' or proc.returncode:note(proc.stdout.strip()[-800:])
        return proc
    x2=(d/'x2').exists() and os.environ.get('CUDA_VISIBLE_DEVICES','0') not in ('','-1')
    p=invoke('klu',['auto' if x2 else 'cpu'])
    backend='KLU'
    errors=[]
    if x2 and p.returncode in (42,3):
        # A large estimated fill / solve workload or an unsuccessful CPU solve.
        q=invoke('x2')
        if q.returncode==0:
            v=invoke('verify')
            if not v.returncode:
                p=q;backend='X2'
            else:errors.append(v.stdout)
        else:errors.append(q.stdout)
        if errors:
            note('X2 unavailable or failed independent validation; rerunning with CPU KLU')
            p=invoke('klu',['cpu'])
    if p.returncode:raise RuntimeError('matrix solve failed '+(p.stdout+'\n'+'\n'.join(errors))[-700:])
    if backend=='KLU':v=invoke('verify')
    if v.returncode:raise RuntimeError('residual check failed '+v.stdout[-400:])
    eta=[float(x)for x in re.findall(r'\beta=([0-9.eE+-]+)',v.stdout)]
    if not eta or max(eta)>1.e-10:raise RuntimeError('no verified solution')
    note(f'backend={backend} columns={len(eta)} max_eta={max(eta):.6g}')
    return f'solved {len(eta)} RHS, residual {max(eta):.3g}'
