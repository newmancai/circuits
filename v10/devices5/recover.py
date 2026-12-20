"""Late Newton iterations may switch to the unmodified host load. No
previously issued stamps are re-applied. Resynchronize state on the next
vector call and retain the original time integrator and retry strategy."""
from pathlib import Path
import sys
v=Path(sys.argv[1])
p=v/'prune.py'
s=p.read_text()
s+=r'''
def upd(a,b):
 global model
 assert model.count(a)==1,(a,model.count(a))
 model=model.replace(a,b)
upd('static int h2seq,',"""extern int h2steps,h2badstep;
static int h2trigger,h2resync,h2limit,h2callsAt,h2stepId=-1,h2spill,h2initial,h2policy;
static int h2seq,""")
upd('static void h2mos_summary(void){',r"""static void h2mos_summary(void){
    fprintf(stderr,"\nSIMD rescue=%d trips=%d\n",h2spill,h2trigger);
""")
upd('h2once=1;',"""h2once=1;
        h2limit=getenv("H2_LIMIT")?atoi(getenv("H2_LIMIT")):0;
        h2policy=getenv("H2_PROTECT")?atoi(getenv("H2_PROTECT")):0;
        h2initial=getenv("H2_BEGIN")?atoi(getenv("H2_BEGIN")):0;""")
upd('    double t0=h2now();',"""    if(h2stepId!=h2steps){h2stepId=h2steps;h2callsAt=0;}
    h2callsAt++;
    if((h2limit&&h2callsAt>h2limit)||(h2policy&&h2badstep>=h2policy)||
       (h2initial&&h2steps<h2initial)){
        h2trigger+=!h2resync;
        h2spill++;h2resync=1;
        return 0;
    }
    double t0=h2now();""")
upd('if(fresh){\nD[0*H2T]','if(fresh||h2resync){\nD[0*H2T]')
upd('    h2seq++;','    h2resync=0;\n    h2seq++;')
'''
p.write_text(s)
