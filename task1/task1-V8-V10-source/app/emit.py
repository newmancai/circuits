"""Generate a real-RHS CLI while keeping benchmark and numerical sources pinned."""
from pathlib import Path as P
import sys
out=P(sys.argv[1])
out.mkdir(exist_ok=True)
def read(name):return P(name).read_text(encoding='utf8')
def emit(name,s): (out/name).write_text(s,encoding='utf8')
def replace(s,old,new):
    assert s.count(old)==1,old
    return s.replace(old,new)
# Start from the same parser as the benchmark. Remove manufactured solutions entirely.
p=read('input.inc')
p=p[:p.index('    double normA=')]
p=replace(p,'n<1000000&&total','n<2000000&&total')
p=replace(p,'*ref=new double[n],','')
p='\n'.join(l for l in p.splitlines() if 'ref[' not in l)
p+=r'''
    for(int i=0;i<n;i++)r[i+1]+=r[i];
    RealRHS inputRhs;
    inputRhs.load(argv[2],n);
    printf("matrix=%s n=%d nnz=%d cols=%d\n",file,n,m,inputRhs.cols);
'''
emit('real.inc',p)
g=read('solver.cu')
emit('wide.cu',replace(g,'#include "input.inc"','#include "wide.inc"'))
emit('wide.inc',replace(read('input.inc'),'n<1000000&&total','n<2000000&&total'))
i=g.index('int main(')
k=g.index('    int threads=getenv')
g=g[:i]+r'''
#include "app/io.h"
int main(int argc,char **argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    require(argc==4,"v10_gpu_solve A.mtx B.mtx X.mtx");
    const char *file=argv[1],*order="auto";
    int version=10,tail=0,thr=8;
    #include "real.inc"
    if(n>=1000000&&!getenv("SYMBOLIC_BUDGET"))setenv("SYMBOLIC_BUDGET","275000000",0);
'''+g[k:]
g=replace(g,'    #include "test.inc"',r'''    Engine engine;
    OK(cudaHostRegister(a,m*8,cudaHostRegisterDefault));
    OK(cudaHostRegister(b,n*8,cudaHostRegisterDefault));
    OK(cudaHostRegister(x,n*8,cudaHostRegisterDefault));
    engine.init(plan,m,true,version,r,j);
    for(int col=0;col<inputRhs.cols;col++){
        copy_n(inputRhs.values.data()+size_t(col)*n,n,b);
        double start=now();
        engine.solve(a,m,b,x,true);
        inputRhs.check(col,r,j,a,x,now()-start);
    }
    OK(cudaHostUnregister(a));OK(cudaHostUnregister(b));OK(cudaHostUnregister(x));
    inputRhs.save(argv[3]);''')
emit('real.cu',g)
cpu=read('small/small.cpp')
cpu=cpu[:cpu.index('int main(')]+r'''
#include "app/io.h"
int main(int argc,char **argv){
    setvbuf(stdout,NULL,_IOLBF,0);
    require(argc==4,"v10_cpu_solve A.mtx B.mtx X.mtx");
    const char *file=argv[1],*order="amd";
    int nt=config("HOST_THREADS",16);
    require(nt>=1&&nt<=48,"HOST_THREADS");
    #include "real.inc"
'''+cpu[cpu.index('    omp_set_num_threads'):cpu.index('    double t=now();')]
cpu=cpu.replace('    double analysis=now()-t0;','')
timer=next(line for line in cpu.splitlines() if line.startswith("static double now()"))
cpu=replace(cpu,timer,'#ifdef _WIN32\n#include <chrono>\nstatic double now(){return chrono::duration<double,milli>(chrono::steady_clock::now().time_since_epoch()).count();}\n#else\n'+timer+'\n#endif')
cpu+=r'''
    for(int col=0;col<inputRhs.cols;col++){
        copy_n(inputRhs.values.data()+size_t(col)*n,n,b);
        double start=now();
        if(!col)cpu.apply<false>(a,b,x);
        else cpu.apply<true>(a,b,x);
        inputRhs.check(col,r,j,a,x,now()-start);
    }
    inputRhs.save(argv[3]);
}
'''
emit('real.cpp',cpu)
assert 'ref[' not in g+cpu+p and 'verify(' not in g+cpu+p and 'PAIRED_RHS' not in g+cpu+p
