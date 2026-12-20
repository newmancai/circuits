"""Finalize one automatic policy before evaluating the extra numerical set."""
from pathlib import Path as P
import sys,runpy
out=P(sys.argv[1])
runpy.run_path('boost/generate.py',run_name='__main__')
def change(name,old,new):
    p=out/name
    s=p.read_text()
    assert s.count(old)==1
    p.write_text(s.replace(old,new))
# Use double-precision coefficient spread and structural imbalance only.
# No choice based on solution, observed accuracy or filename.
change('v.cu','    int equilibrate=tune("EQUIL",0);',r'''    int defaultEq=0;
    if(automatic&&sym&&m>=16LL*n){
        int missing=0;double lo=INFINITY,hi=0.;
        for(int i=0;i<n;i++){
            bool present=false;
            for(int k=r[i];k<r[i+1];k++)if(a[k]!=0){
                lo=min(lo,abs(a[k]));hi=max(hi,abs(a[k]));
                present|=(j[k]==i);
            }
            missing+=!present;
        }
        if(missing>n/5&&lo<ldexp(hi,-52))defaultEq=2;
    }
    int equilibrate=tune("EQUIL",defaultEq);
    printf("coefficient mode=%d\n",equilibrate);''')
# The only difference for the original comparator past one million rows
# is the parser's accepted n limit; use the frozen executable below it.
(out/'v10wide.cu').write_text(P('solver.cu').read_text().replace('#include "engine.cuh"','#include "../engine.cuh"').replace('#include "planner.h"','#include "../planner.h"'))
# In this variant the original engine must see the original kernels.
assert (out/'input.inc').read_text().replace('n<2000000&&total','n<1000000&&total')==P('input.inc').read_text()
shutil=__import__('shutil')
shutil.copyfile('test.inc',out/'frozen_test.inc')
change('v10wide.cu','#include "test.inc"','#include "frozen_test.inc"')
s=P('challenge/setup.py').read_text()
runpy.run_path('challenge/setup.py',run_name='__main__')
change('family.cpp','n<1000000&&total','n<2000000&&total')
