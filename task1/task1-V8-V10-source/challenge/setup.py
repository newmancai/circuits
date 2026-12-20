"""A stronger set of *additional* benchmarks. Original results are immutable."""
import sys,pathlib
p=pathlib.Path
dst=p(sys.argv[1])
r=p('reference.cpp').read_text().replace('#include "options.inc"',r'''#include "options.inc"
    if(const char *s=getenv("FAMILY")){
        int f=!strcmp(s,"multi")?CUDSS_FACTORIZATION_ALG_MULTIBLOCK:CUDSS_FACTORIZATION_ALG_GENERAL;
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_FACTORIZATION_ALG,&f,sizeof(f)));
        printf("factor policy=%s code=%d\n",s,f);
    }
    if(getenv("NOMATCH")){
        int ma=CUDSS_MATCHING_ALG_NONE;
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_MATCHING_ALG,&ma,sizeof(ma)));
        puts("matching none");
    }
''')
(dst/'family.cpp').write_text(r)
# One fixed correction regardless of the manufactured x. Include computing
# the high precision residual, triangular solve and addition in all times.
s=p('klu.cpp').read_text()
s=s[:s.index('    copy_n(b,n,x);solve(x);double first=')]+r'''
    auto ir=[&](){
        copy_n(b,n,x);solve(x);
        for(int i=0;i<n;i++){
            long double v=b[i];
            for(int t=r[i];t<r[i+1];t++)v-=(long double)a[t]*x[j[t]];
            correction[i]=double(v);
        }
        solve(correction.data());
        for(int i=0;i<n;i++)x[i]+=correction[i];
    };
    ir();double first=now()-t0;verify();
    printf("KLU_IR first=%.8f\n",first);
    for(int it=-2;it<loops;it++){
        double t=now();
        require(klu_refactor(ptr.data(),row.data(),val.data(),s,d,&cfg),"KLU refactor");
        double u=now();ir();
        double stop=now();verify();
        printf("Ktrial it=%d rf=%.8f solve_ir=%.8f ms=%.8f\n",it,u-t,stop-u,stop-t);
    }
    klu_free_numeric(&d,&cfg);klu_free_symbolic(&s,&cfg);
    puts("KLU_PASS");
}
'''
(dst/'ki.cpp').write_text(s)
