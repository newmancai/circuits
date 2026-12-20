"""Drop the unreachable charge paths for a separate DC evaluator.
The original device limiting and nonlinear residual computations remain."""
from pathlib import Path as P
import re,sys
dst=P(sys.argv[1])
w=int(sys.argv[2])
t=(dst/'batch.ispc').read_text()
b=P(sys.argv[3],'body.inc').read_text()
# CKTmode & MODETRANOP with !MODEUIC: ChargeComputationNeeded is false.
# CKTbypass is guarded off as for transients.
b=b.replace('goto line755;',';').replace('cfg.CKTbypass','0')
first=b.index('if ((F(115) < 0) || (!ChargeComputationNeeded))')
p=b.index('{   qgate',first)
q=b.index('goto finished;',p)
r=b.index('if ((F(35) == 0)',b.index('finished:'))
s=b.index('if (!ChargeComputationNeeded)',r)
z=b.index('line850:',s)+len('line850:')
end=b.index('goto line900;',z)
rest=b.index('line900:',end)+len('line900:')
b=b[:first]+b[p:q]+'}\n'+b[r:s]+b[z:end]+b[rest:]
b=b.replace('goto line850;',';').replace('line1000:','')
assert 'goto'not in b and 'bsIntegrate'not in b
flag={20:0,35:0,36:0,37:0,39:0,80:2,83:2,85:1,86:1,89:0,95:0,96:0,115:0}
for k,a in flag.items():b=b.replace(f'F({k})',f'({a}.0)')
b=b.replace('fabs(','abs(')
b=re.sub(r'(?<![.\w])((?:\d+\.\d*|\.\d+)(?:[Ee][-+]?\d+)?|\d+[eE][-+]?\d+)(?![\w.])',r'\1d',b)
if 'pack_exp' in t:
 for m in ('exp','log'):b=re.sub(r'\b'+m+r'\s*\(','pack_'+m+'(',b)
a=t.index(' int noncon=0;')
c=t.index(' W(H2W)=noncon;',a)
t=t[:a]+' int noncon=0;\n'+b+'\n'+t[c:]
t=t.replace('export void batch8','export void batchDC')
assert 'batchDC' in t and f'H2T={w},' in t
(dst/'dc.ispc').write_text(t)
with (dst/'prune.py').open('a')as f:f.write(r'''
upd('static int h2seq,',"""extern void batchDC(const H2Mos*,const double*,double*,double*);
static int h2dc,h2counter,h2dcsuccess,h2dcwatch;
static int h2seq,""")
upd('    if(!h2tran)return 0;',"""    int dc=!h2tran;
    if(dc&&(!(ckt->CKTmode&(MODETRANOP|MODEDCOP))||
       (ckt->CKTmode&(MODEDCTRANCURVE|MODEAC|MODETRAN|MODEINITSMSIG|MODEUIC|MODEINITPRED|MODEINITTRAN))))return 0;""")
upd('h2once=1;',"""h2once=1;
        h2dc=getenv("H2_DC_MODEL")?atoi(getenv("H2_DC_MODEL")):0;""")
upd('static void h2mos_summary(void){',r"""static void h2mos_summary(void){
    fprintf(stderr,"\nCASEPACK dccalls=%d dcsuccess=%d\n",h2counter,h2dcsuccess);
""")
cut('    if(!h2use||!(ckt->CKTmode&MODETRAN)', '    double t0=h2now();',"""    if(!h2use)return 0;
    if(dc){
        h2counter++;
        if(!h2dc||h2use!=2)return 0;
        if(ckt->CKTbypass||!ckt->CKTstate0){h2resync=1;return 0;}
    }else{
        if(!(ckt->CKTmode&MODETRAN)||ckt->CKTintegrateMethod!=TRAPEZOIDAL||
            (ckt->CKTmode&(MODEINITSMSIG|MODEDCTRANCURVE|MODETRANOP))||ckt->CKTbypass||
            ckt->CKTorder<1||ckt->CKTorder>2||!ckt->CKTstate0||!ckt->CKTstate1||
            ((ckt->CKTmode&MODEINITPRED)&&!ckt->CKTstate2)){h2use=0;return 0;}
        if(h2stepId!=h2steps){h2stepId=h2steps;h2callsAt=0;}
        h2callsAt++;
        if((h2limit&&h2callsAt>h2limit)||(h2policy&&h2badstep>=h2policy)||
           (h2initial&&h2steps<h2initial)){
            h2trigger+=!h2resync;
            h2spill++;h2resync=1;
            return 0;
        }
    }
""")
upd('for(int j=11;j<=16;j++)D[', 'if(!dc)for(int j=11;j<=16;j++)D[')
upd('            batch8(h,fixed+i*H2P', '            (dc?batchDC:batch8)(h,fixed+i*H2P')
upd('sweepMosCalls+=h->count;', 'if(!dc)sweepMosCalls+=h->count;else h2dcsuccess++;')
upd('for(int j=0;j<=16;j++)ckt->CKTstate0', 'for(int j=0;j<=(dc?10:16);j++)ckt->CKTstate0')
upd('            ckt->CKTstate0[start+19]=', '            if(!dc)ckt->CKTstate0[start+19]=')
upd('            ckt->CKTstate0[start+21]=', '            if(!dc)ckt->CKTstate0[start+21]=')
upd('            ckt->CKTstate0[start+28]=', '            if(!dc)ckt->CKTstate0[start+28]=')
''')
