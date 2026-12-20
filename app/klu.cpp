// Cold path for one matrix, one symbolic plan and one numeric factor for all columns.
#include "reader.hpp"
#ifdef SPICEX_SYSTEM_KLU
#include <suitesparse/klu.h>
#else
#include "ngspice/klu.h"
#endif
#include <string>
#include <limits>
int main(int argc,char **argv){
    insist(argc==5,"A B X auto|cpu");
    MM a(argv[1]), b(argv[2]);
    const int n=a.n;
    insist(n==a.m&&!a.arrayFile&&a.z>0&&a.z<12000000,"square real sparse coefficient matrix");
    auto x=b.values(n);
    std::vector<Item> entries;
    entries.reserve(a.symmetric?2*a.z:a.z);
    for(int t=0;t<a.z;t++){
        int i,j;double v=a.entry(i,j);
        entries.push_back({i,j,v});
        if(a.symmetric && i!=j)entries.push_back({j,i,v});
    }
    stable_sort(entries.begin(),entries.end(),[](Item l,Item r){
        return l.j==r.j?l.i<r.i:l.j<r.j;
    });
    vector<int> p(n+1),i;
    vector<double> v;
    int tiny=0,missing=n;
    for(size_t k=0;k<entries.size();){
        auto e=entries[k++];
        while(k<entries.size()&&entries[k].i==e.i&&entries[k].j==e.j)e.a+=entries[k++].a;
        insist(isfinite(e.a),"nonfinite duplicate sum");
        if(e.a==0.)continue;
        if(e.i==e.j){--missing; tiny+=(abs(e.a)<1.e-14);}
        i.push_back(e.i);v.push_back(e.a);++p[e.j+1];
    }
    insist(!v.empty(),"zero matrix");
    for(int j=0;j<n;j++)p[j+1]+=p[j];
    klu_common c;
    insist(klu_defaults(&c),"KLU defaults");
    auto *sym=klu_analyze(n,p.data(),i.data(),&c);
    insist(sym!=nullptr,"symbolic analysis");
    double factor=std::max(0.,sym->est_flops),stored=std::max(double(i.size()),sym->lnz+sym->unz);
    // Approximate cold-start crossover only. This choice is verified after solving.
    double cpu_s=factor/2.e9+stored*b.m/4.e8;
    double gpu_s=.85+factor/4.e10+(i.size()+double(n)*b.m)*16./3.e10;
    // Large diagonal deficiency can make an unweighted KLU order costly.
    // X2 selects matching and directed ordering for this regime.
    if(missing>n/5)cpu_s*=2.;
    bool gpu=(std::string(argv[4])=="auto" && cpu_s>gpu_s);
    printf("n=%d columns=%d nnz=%zu blocks=%d lnz=%.0f flops=%.0f weak_diag=%d estimate_cpu=%.5g estimate_gpu=%.5g\n",
           n,b.m,i.size(),sym->nblocks,sym->lnz,factor,missing+tiny,cpu_s,gpu_s);
    if(gpu){klu_free_symbolic(&sym,&c);return 42;}
    auto *num=klu_factor(p.data(),i.data(),v.data(),sym,&c);
    insist(num!=nullptr && c.status==KLU_OK,"KLU numeric factorization");
    insist(klu_solve(sym,num,n,b.m,x.data(),&c),"KLU solve");
    klu_free_numeric(&num,&c);klu_free_symbolic(&sym,&c);
    auto *f=fopen(argv[3],"w");insist(f!=nullptr,"output");
    fprintf(f,"%%%%MatrixMarket matrix array real general\n%d %d\n",n,b.m);
    for(double a:x){insist(isfinite(a),"invalid solution");fprintf(f,"%.17g\n",a);}
    insist(!ferror(f)&&!fclose(f),"solution write");
    return 0;
}
