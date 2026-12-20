"""Inspect every actual solve and optionally shorten the path to a valid DC
seed. Every accepted OP must converge under the deck's own equations."""
from pathlib import Path as P
import sys
d=P(sys.argv[1])/'ngspice-47/src'
def start(name):
 global p,s
 p=d/name;a=p.with_name('hh-'+p.name)
 if not a.exists():a.write_bytes(p.read_bytes())
 s=a.read_bytes().decode('latin1')
def once(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
def done():p.write_bytes(s.encode('latin1'))
start('maths/KLU/klusmp.c')
idx=s.index('\nSMPsolve (')
idx=s.rfind('\nvoid',0,idx)
assert idx>0
block=P('engine/observe.inc').read_text()
if P('engine/ground.inc').exists():
 pos=block.index('static void hh_end(')
 block=block[:pos]+P('engine/ground.inc').read_text()+'\n'+block[pos:]
 block=block.replace('if(hh_check)atexit(hh_end);','if(hh_check)atexit(hh_end);\n        if(hh_check&&getenv("H2_GROUND"))hg_mode=atoi(getenv("H2_GROUND"));')
 block=block.replace('    hh_ok=hh_seen;','    hh_ok=hh_seen;\n    if(hg_mode)hg_apply(a);')
s=s[:idx]+'\n'+block+'\n'+s[idx:]
idx=s.index('\nSMPsolve (')
idx=s.index('        ret = klu_solve (',idx)
end=s.index(';',idx)+1
s=s[:idx]+'        hh_begin_solve(Matrix->SMPkluMatrix);\n'+s[idx:end]+'\n        if(ret)hh_after_solve(Matrix->SMPkluMatrix);'+s[end:]
if P('engine/factor.inc').exists():
 i=s.index('\nSMPluFac (');j=s.index('\nSMPreorder (')
 pos=s.rfind('\nint',0,min(i,j));assert pos>0
 s=s[:pos]+'\n'+P('engine/factor.inc').read_text()+'\n'+s[pos:]
 i=s.index('\nSMPluFac (')
 j=s.index('        ret = klu_refactor (',i);k=s.index(';',j)+1
 s=s[:j]+'''        if(fc_reuse(Matrix->SMPkluMatrix)){ret=1;}
        else{
'''+s[j:k]+'''
            fc_record(Matrix->SMPkluMatrix,ret);
        }'''+s[k:]
 j=s.index('{',s.index('\nSMPreorder ('))+1
 s=s[:j]+'\n    fc_reorder();'+s[j:]
 if P('study/preplan.inc').exists():
  # Declarations are inserted immediately after the cache layout helpers.
  i=min(s.index('\nSMPluFac ('),s.index('\nSMPreorder ('))
  pos=s.rfind('\nint',0,i)
  s=s[:pos]+'\n'+P('study/preplan.inc').read_text()+'\n'+s[pos:]
  once('    fc_reorder();','    fc_reorder();kf_clear();')
  once('if(fc_reuse(Matrix->SMPkluMatrix)){ret=1;}', 'if(fc_reuse(Matrix->SMPkluMatrix)||kf_run(Matrix->SMPkluMatrix)){ret=1;}')
done()
start('spicelib/analysis/cktop.c')
if P('study/escape.inc').exists():
 once('        converged = NIiter (ckt, iterlim);\n        if (converged == 0)\n            return converged;', '''        int hc_base=ckt->CKTstat->STATnumIter;
        hc_enter(ckt,1);
        converged = NIiter (ckt, iterlim);
        hc_leave(converged,ckt->CKTstat->STATnumIter-hc_base);
        if (converged == 0)
            return converged;''')
 i=s.index('static int dynamic_gmin(CKTcircuit *')
 s=s[:i]+'extern void hc_enter(CKTcircuit*,int);\nextern void hc_leave(int,int);\n'+s[i:]
once('static int dynamic_gmin(CKTcircuit *', 'int hh_try_max;\nstatic int dynamic_gmin(CKTcircuit *')
a='        converged = NIiter (ckt, ckt->CKTdcTrcvMaxIter);'
i=s.index(a,s.index('dynamic_gmin (CKTcircuit'))
s=s[:i]+r'''        int budget=ckt->CKTdcTrcvMaxIter;
        const char *h=getenv("H2_HOMOTOPY");
        if(h&&atoi(h)>0&&atoi(h)<budget)budget=atoi(h);
        hh_try_max=(h&&budget<ckt->CKTdcTrcvMaxIter)?budget:0;
        converged = NIiter (ckt,budget);
        hh_try_max=0;
'''+s[i+len(a):]
a='        iters = ckt->CKTstat->STATnumIter - iters;'
i=s.index(a,s.index('dynamic_gmin (CKTcircuit'))+len(a)
s=s[:i]+r'''
        if(getenv("H2_DC_TRACE"))
            fprintf(stderr,"H2OP gmin=%.17g conv=%d iter=%d total=%d\n",ckt->CKTdiagGmin,converged,iters,ckt->CKTstat->STATnumIter);
'''+s[i:]
if P('study/escape.inc').exists():
 once('        converged = NIiter (ckt,budget);','        hc_enter(ckt,2);\n        converged = NIiter (ckt,budget);\n        hc_leave(converged,ckt->CKTstat->STATnumIter-iters);')
done()
start('maths/ni/niiter.c')
if P('study/escape.inc').exists():
 once('static int msgcount = 0;',P('study/escape.inc').read_text()+'\nstatic int msgcount = 0;')
 once('            if (iterno > maxIter) {','            if (iterno > maxIter || (hc_kind && hc_escape(ckt,iterno,maxIter))) {')
if P('study/track.inc').exists():
 once('static int msgcount = 0;',P('study/track.inc').read_text()+'\nstatic int msgcount = 0;')
 once('    for (;;) {\n\n        ckt->CKTnoncon = 0;', '    for (;;) {\n        if(!h2tran)hprobe(ckt,iterno,ipass);\n        ckt->CKTnoncon = 0;')
once('    if (maxIter < 100)\n        maxIter = 100;', '''    extern int hh_try_max;
    if(hh_try_max>0 && (ckt->CKTdiagGmin>0.||h2tran))maxIter=hh_try_max;
    else if (maxIter < 100)
        maxIter = 100;''')
done()
start('spicelib/analysis/dctran.c')
import os
def enable_first_dc(text):
 if not os.getenv('H2_DC_FORK'):return text
 prefix='        extern void hh_accepted_point(KLUmatrix *);'
 assert text.count(prefix)==1
 return text.replace(prefix,'''        extern void hh_checkpoint(void) __attribute__((weak));
        if(ckt->CKTtime==0.0 && ckt->CKTkluMODE && hh_checkpoint)hh_checkpoint();
'''+prefix)
once('    int converged;',r'''    int converged;
    static int hh_stage=-1,hh_cap,hh_it;
    extern int hh_try_max;
    if(hh_stage<0){
        hh_stage=getenv("H2_STEPS")!=NULL;
        hh_cap=getenv("H2_TRAN_TRY")?atoi(getenv("H2_TRAN_TRY")):0;
        if(hh_cap>99||hh_cap<0)hh_cap=0;
    }''')
once('            converged = NIiter(ckt,ckt->CKTtranMaxIter);',r'''            int hh_before=ckt->CKTstat->STATnumIter;
            hh_try_max=hh_cap;
            if(hh_trust>=10 && hh_trust<=13){
                int itl=ckt->CKTtranMaxIter>1?ckt->CKTtranMaxIter:10;
                if(hh_last*5>=4*itl || hh_tail>0)hh_try_max=0;
            }
            converged = NIiter(ckt,ckt->CKTtranMaxIter);
            hh_try_max=0;
            hh_it=ckt->CKTstat->STATnumIter-hh_before;
            if(hh_stage&&converged)
                fprintf(stderr,"H2_TRY %.16g %.16g %d %d %d 0\n",ckt->CKTtime,ckt->CKTdelta,ckt->CKTorder,hh_it,converged);''')
once('            error = CKTtrunc(ckt,&newdelta);',r'''            error = CKTtrunc(ckt,&newdelta);
            if(hh_stage)
                fprintf(stderr,"H2_TRY %.16g %.16g %d %d 0 %.16g\n",ckt->CKTtime,ckt->CKTdelta,ckt->CKTorder,hh_it,newdelta/ckt->CKTdelta);''')
once('    if(!error)historyAccepted(ckt);',r'''    if(!error){
        extern void hh_accepted_point(KLUmatrix *);
        if(ckt->CKTkluMODE)hh_accepted_point(ckt->CKTmatrix->SMPkluMatrix);
        historyAccepted(ckt);
    }''')
s=enable_first_dc(s)
if P('engine/risk.inc').exists():
 once('static int hh_stage=-1,hh_cap,hh_it;', 'static int hh_stage=-1,hh_cap,hh_it,hh_trust,hh_last,hh_tail;')
 once('        hh_stage=getenv(', '        hh_trust=getenv("H2_TRUST")?atoi(getenv("H2_TRUST")):0;\n        hh_stage=getenv(')
 point='            hh_it=ckt->CKTstat->STATnumIter-hh_before;'
 if P('study/escape.inc').exists():
  once(point,point+'''
            extern int hc_used(void);
            static int guard_failures,guard_limit=-1;
            if(guard_limit<0)guard_limit=getenv("H2_NEWTON_GUARD")?atoi(getenv("H2_NEWTON_GUARD")):0;
            if(guard_limit>0&&converged&&hc_used()&&++guard_failures>=guard_limit){
                fprintf(stderr,"GUARD retry t=%.17g dt=%.17g status=%d count=%d\\n",ckt->CKTtime,ckt->CKTdelta,converged,guard_failures);
                exit(97);
            }''')
 once(point,point+'\n'+P('engine/risk.inc').read_text())
once('        rc=NIiter(c,maxiter);',r'''        const char *polish=getenv("H2_POLISH");
        int depth=polish?atoi(polish):0;
        if(depth>0 && depth<=9 && c->CKTgmin>0.){
            double g=c->CKTgmin;
            for(int j=1;j<depth;j++)g*=c->CKTgminFactor;
            for(int j=0;j<depth;j++){
                c->CKTdiagGmin=(j+1==depth)?c->CKTgmin:g;
                c->CKTmode=cont;
                c->CKTnoncon=1;
                rc=NIiter(c,maxiter);
                if(rc)exit(97);
                g/=c->CKTgminFactor;
            }
            c->CKTdiagGmin=c->CKTgshunt;
            c->CKTmode=cont;
        }
        rc=NIiter(c,maxiter);''')
once('    }else rc=CKTop(c,first,cont,maxiter);',r'''    }else{
        const char *mode=getenv("H2_SEED");
        int steps=mode?atoi(mode):0;
        if(steps>=1&&steps<=101){
            int saved=c->CKTdcTrcvMaxIter;
            int noop=c->CKTnoOpIter;
            if(steps!=101)c->CKTdcTrcvMaxIter=steps;
            c->CKTnoOpIter=1;
            rc=CKTop(c,first,cont,maxiter);
            c->CKTdcTrcvMaxIter=saved;
            c->CKTnoOpIter=noop;
            if(rc)exit(97);
        }else rc=CKTop(c,first,cont,maxiter);
    }''')
done()
