from pathlib import Path as P
import sys,shutil
dst=P(sys.argv[1])/'src'
import os
if os.getenv('BACKEND','flat')=='flat':
 from flat import flatten
 (dst/'compact.cuh').write_text(flatten())
elif os.getenv('BACKEND','flat')=='stripe':
 (dst/'compact.cuh').write_text(P('compact/stripe.cuh').read_text().replace('StripeSchedule','ThinSchedule'))
else:shutil.copyfile('compact/compact.cuh',dst/'compact.cuh')
p=dst/'engine.cuh';s=p.read_text()
def once(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
once('struct Engine {','#include "compact.cuh"\nstruct Engine {\n    ThinSchedule thin;int thinFallbacks=0;')
once('        samples.init(p.depth);','        samples.init(p.depth);\n        if(graph&&!rescue)thin.setup(*this,p);')
once('    void launch(cudaEvent_t *ev){','    void launch(cudaEvent_t *ev,bool original=false){')
i=s.index('    void launch(cudaEvent_t')
j=s.index('        int k=0;',i)
k=s.index('        if(dc)restoreColumns',j)
s=s[:j]+'''        if(thin.enabled&&!original){thin.run(g,stream,ev);}
        else{
'''+s[j:k]+'''        }
'''+s[k:]
once('        calls++;\n        for(int k=0;;k++){','''        calls++;
        bool trialThin=thin.enabled;
        for(int k=0;;k++){''')
once('            if(status[0]){','''            // A tiny factor layout is incompatible with the usual IR kernels.
            // Restore the complete original factorization before any IR request.
            if(trialThin && (status[0]||status[1])){
                thinFallbacks++;trialThin=false;
                launch(nullptr,true);--k;continue;
            }
            if(status[0]){''')
once('        float times[4];','        if(thin.enabled)printf("thin_fallback=%d\\n",thinFallbacks);\n        float times[4];')
p.write_text(s)
if os.getenv('BACKEND','flat')=='flat':
 i=s.index('    void launch(cudaEvent_t')
 s=s[:i]+s[i:].replace('        if(segments){','        if(segments&&(!thin.enabled||original)){',1)
 p.write_text(s)
