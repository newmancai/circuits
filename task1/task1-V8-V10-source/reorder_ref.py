"""Create an explicitly marked, short diagnostic from reference.cpp.
The captured P,Q may produce billions of stored entries, so use 1 measured
round (three recomputations) for that cross-test only. No headline result
comes from this path.
"""
import sys,pathlib
out=pathlib.Path(sys.argv[1])
s=pathlib.Path('reference.cpp').read_text()
s=s.replace('for(int i=-2;i<7;i++){','for(int i=permfile?0:-2;i<(permfile?1:7);i++){')
s=s.replace('#include "options.inc"',r'''#include "options.inc"
    if(getenv("MATCH_NONE")){
        int ma=CUDSS_MATCHING_ALG_NONE;
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_MATCHING_ALG,&ma,sizeof(ma)));
        puts("matching none");
    }''')
assert 'permfile?1:7' in s and 'matching none' in s
out.write_text(s)
