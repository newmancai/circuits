from pathlib import Path
import sys
d=Path(sys.argv[1])/'ngspice-47/src'
p=d/'spicelib/analysis/dctran.c'
t=p.read_bytes().decode('latin1')
def edit(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
edit('#include "ngspice/ftedebug.h"','#include "ngspice/ftedebug.h"\n'+Path('sweep/predict.inc').read_text())
edit('converged = CKTop(ckt,','converged = sweep_op(ckt,')
edit('            h2tran=0;h2steps++;',r'''            h2tran=0;h2steps++;
            if(getenv("H2_WATCH") && h2badstep>=4 && 8*h2badstep>h2steps/2) {
                fprintf(stderr,"SWEEP_RETRY excessive failed Newton steps=%d fails=%d\n",h2steps,h2badstep);
                exit(97);
            }''')
p.write_bytes(t.encode('latin1'))
p=d/'maths/ni/niiter.c';t=p.read_bytes().decode('latin1')
edit('            if(ferror(f)||fclose(f))exit(95);',r'''            if(getenv("H2_PQ")){
                if(!s->KLUmatrixNumeric||!s->KLUmatrixSymbolic)exit(95);
                fwrite(s->KLUmatrixNumeric->Pnum,4,n,f);
                fwrite(s->KLUmatrixSymbolic->Q,4,n,f);
            }
            if(ferror(f)||fclose(f))exit(95);''')
edit('    h2ctl[5]=h2sleep;',r'''    h2ctl[5]=h2sleep;
    h2ctl[8]=h2steps;h2ctl[9]=h2solves;
    ((double*)h2ctl)[5]=c->CKTtime;
    ((double*)h2ctl)[6]=h2now();''')
p.write_bytes(t.encode('latin1'))
