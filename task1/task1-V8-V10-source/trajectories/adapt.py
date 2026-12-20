"""Build stand-alone trajectory drivers using the frozen solver and reference code."""
from pathlib import Path as P
import csv,sys,gzip,hashlib,shutil
out=P(sys.argv[1]);home=P('trajectories')
for row in csv.DictReader((home/'index.csv').open()):
    c=row['case']
    p=home/(c+'.frames.gz')
    assert hashlib.sha256(p.read_bytes()).hexdigest()==row['gzip_sha256']
    with gzip.open(p,'rb') as f,(out/(c+'.frames')).open('wb') as w:
        shutil.copyfileobj(f,w)
    assert hashlib.sha256((out/(c+'.frames')).read_bytes()).hexdigest()==row['frames_sha256']
inputs=(home/'load.inc').read_text()
def loop(cold,run,scale='1.'):
    # Two throws at frame 0 after the initial solve; measure all actual calls including frame 0.
    return """
    const double cold_ms="""+cold+""";
    printf("initial ms=%.9f\\n",cold_ms);
    verify();
    for(int it=-2;it<nf;it++){
        prepareFrame(std::max(0,it));
        const double start_ms=now();
        """+run+"""
        const double elapsed=(now()-start_ms)*"""+scale+""";
        verify(it<0?-1.:elapsed);
    }
    printf("COMPLETE frames=%d\\n",nf);
    """
# Exact same plan generation and guarded Engine::solve as the primary solver.
s=P('solver.cu').read_text().replace('#include "input.inc"',inputs)
t=P('test.inc').read_text().split('    double first=now()-begin;')[0]
t+=loop('now()-begin','engine.solve(a,m,b,x,true);')
t+="""
    printf("checks calls=%d corrections=%d above=%d\\n",engine.calls,engine.corrections,engine.unsatisfied);
    if(pinned){ OK(cudaHostUnregister(a));OK(cudaHostUnregister(b));OK(cudaHostUnregister(x)); }
"""
(out/'v.cu').write_text(s.replace('#include "test.inc"',t))
c=P('cpu.cpp').read_text().replace('#include "input.inc"',inputs)
c=c.split('    if(gen){')[0]+"""
    OK(CKTSO_Solve(s,b,x,threads==1,false));
"""+loop('now()-begin','''if(fused)OK(CKTSO_RefactorizeAndSolve(s,a,b,x,false));
        else{
          OK(CKTSO_Refactorize(s,a));OK(CKTSO_Solve(s,b,x,threads==1,false));
        }''')+"""
    OK(CKTSO_DestroySolver(s));
}
"""
(out/'ck.cpp').write_text(c)
k=P('klu.cpp').read_text().replace('#include "input.inc"',inputs)
body=k[k.index('    klu_common cfg;'):k.index('    printf("klu first=')]
k=k.split('    double t0=now();')[0]+"""
    double t0=now();
    auto &ptr=csc;auto &row=rows;
    double *val=const_cast<double*>(ax);
"""+body.replace('val.data()','val')+loop('first','''require(klu_refactor(ptr.data(),row.data(),const_cast<double*>(ax),s,d,&cfg),"KLU refactor");
        copy_n(b,n,x);solve(x);''')+"""
    klu_free_numeric(&d,&cfg);klu_free_symbolic(&s,&cfg);
}
"""
(out/'k.cpp').write_text(k)
b=P('reference.cpp').read_text()
b=b[:b.index('    FILE *fp=fopen')]+inputs+'\n'+b[b.index('#ifdef CHECK_INPUT'):]
b=b[:b.index('    const char *permfile=')]+'    const char *permfile=nullptr;\n'+b[b.index('    double cold=now();'):]
b=b[:b.index('    printf("first %.9f')]+loop('first','''OK(cudaMemcpyAsync(da,a,m*8,cudaMemcpyHostToDevice,stream));
        OK(cudaMemcpyAsync(db,b,n*8,cudaMemcpyHostToDevice,stream));
        fused();read();info();''','1000.')+b[b.index('    OK(cudaHostUnregister(a)'):]
(out/'d.cpp').write_text(b)
