"""Install instrumentation on a dedicated V2 native build. Keep immutable copies.
Always regenerate from the V2 snapshots, even on an incremental rebuild."""
import sys,hashlib,os,re
from pathlib import Path as P
here=P('nextsp')
root=P('fork47/ngspice-47/src')
name=sys.argv[1]
assert re.fullmatch('nv[A-Za-z0-9]+',name)
tag=P(name);tag.mkdir(exist_ok=False)
saved=P('ns_original');saved.mkdir(exist_ok=True)
def read(file):
    a=root/file;b=saved/file
    if not b.is_file():
        b.parent.mkdir(exist_ok=True,parents=True)
        b.write_bytes(a.read_bytes())
    return b.read_bytes().decode('latin1')
def write(file,s):
    a=root/file
    if not a.exists()or a.read_bytes()!=s.encode('latin1'):a.write_bytes(s.encode('latin1'))
    (tag/a.name).write_bytes(s.encode('latin1'))
def sub(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
def code(t):return (here/t).read_text(encoding='utf8')
for file in ['fork.inc','maths/ni/niiter.c','main.c','maths/KLU/klusmp.c']:
    assert read(file).encode('latin1')==(P('planO')/P(file).name).read_bytes(),file
p='fork.inc';s=read(p)
sub(',cpus=getoption_f("H2_CLIENTS",16);',';int cpus=getoption_f("H2_CLIENTS",16);')
body=code('physical.inc')
helpers,work=body.split('static int nx_adjust_caps')
lo=s.index('static int same_exact(')
hi=s.index('static void group_plan(',lo)
s=s[:lo]+helpers+s[hi:]
lo=s.index('static int group_redirect(')
hi=s.index('static void launch_f(',lo)
s=s[:lo]+'static int nx_adjust_caps'+work+'\n'+s[hi:]
sub('    group_mode=getoption_f("H2_GROUP",0);','    nx_scope();\n    group_mode=getoption_f("H2_GROUP",0);')
sub('group_size[b]>=3','group_size[b]>=nx_group_limit')
sub('for(int count=3;count;--count)','for(int count=nx_group_limit;count;--count)')
sub('if(same_exact(a,b))','if(nx_same_dc(a,b))')
sub('static int live_before(',r'''void nx_snapshot_role(int exiting){
    live_enabled=0;
    if(exiting&&nx_parent==(int)getpid()){nx_join();nx_parent=0;}
}
static int live_before(''')
assert 'same_exact(' not in s
sub('    group_plan(n,cpus);',r'''    extern void nt_batch(void);
    nt_batch();
    group_plan(n,cpus);
    extern int ns_admission(int,int);
    cpus=ns_admission(group_count,cpus);
    extern void nb_plan(const double*,int,int*,int,const int*);
    nb_plan(&rowdata[0][0],n,schedule,group_count,group_owner);''')
sub('    apply_f(ix,0);','    extern void ns_configure(int,int);\n    ns_configure(ix,retry);\n    apply_f(ix,0);')
write(p,s)
p='spicelib/analysis/cktop.c';s=read(p)
i=s.index('static int dynamic_gmin(CKTcircuit *')
s=s[:i]+'\n'+code('control.inc')+'\n'+s[i:]
sub('        hc_enter(ckt,1);','        ns_begin(ckt,1);\n        hc_enter(ckt,1);')
sub('        hc_leave(converged,ckt->CKTstat->STATnumIter-hc_base);','        hc_leave(converged,ckt->CKTstat->STATnumIter-hc_base);\n        ns_end(ckt,converged,ckt->CKTstat->STATnumIter-hc_base);')
sub('        hc_enter(ckt,2);','        ns_begin(ckt,2);\n        hc_enter(ckt,2);')
sub('        hc_leave(converged,ckt->CKTstat->STATnumIter-iters);','        hc_leave(converged,ckt->CKTstat->STATnumIter-iters);\n        ns_end(ckt,converged,ckt->CKTstat->STATnumIter-iters);')
start=s.index('\ndynamic_gmin (CKT');end=s.index('/* Spice3 gmin stepping',start)
piece=s[start:end]
needle='                ckt->CKTdiagGmin /= factor;\n            }'
assert piece.count(needle)==1
s=s[:start]+piece.replace(needle,needle+'\n            ns_step(ckt,OldGmin,&factor);')+s[end:]
write(p,s)
p='maths/ni/niiter.c';s=read(p)
sub('        if (ckt->CKTmode & MODEINITFLOAT) {',r'''        if (ckt->CKTmode & MODEINITFLOAT) {
            extern int ns_recheck_dc(CKTcircuit*);
            if(!h2tran&&!ckt->CKTnoncon&&ns_recheck_dc(ckt))
                ckt->CKTnoncon=1;''')
sub('            sc_begin(ckt,iterno);\n            error = CKTload(ckt);',r'''            sc_begin(ckt,iterno);
            error = CKTload(ckt);
            extern int nb_apply,nb_correct(KLUmatrix*,double*,double*,double);
            if(!error&&!h2tran&&nb_apply&&iterno==0&&
               nb_correct(ckt->CKTmatrix->SMPkluMatrix,ckt->CKTrhs,ckt->CKTrhsOld,ckt->CKTdiagGmin)){
                ckt->CKTnoncon=0;
                sc_begin(ckt,0);
                error=CKTload(ckt);
            }''')
sub('            if(h2served){error=0;}',r'''            extern int nx_reduce(KLUmatrix*,double*,double,int);
            if(!h2served&&!h2order&&ckt->CKTkluMODE)
                h2served=nx_reduce(ckt->CKTmatrix->SMPkluMatrix,ckt->CKTrhs,ckt->CKTdiagGmin,h2tran);
            if(h2served){error=0;}''')
sub('                if(h2tran)h2solveus+=h2now()-h2t;',r'''                if(h2tran)h2solveus+=h2now()-h2t;
                extern void nx_reduced_compare(const double*);
                nx_reduced_compare(ckt->CKTrhs);''')
sub('    if(h2init)return;',r'''    if(h2init)return;
    extern void ns_transient(void);
    ns_transient();''')
sub('            sc_begin(ckt,iterno);',r'''            extern int ns_backend,ns_tr;
            extern void nx_pre(CKTcircuit*,int),nx_after_load(CKTcircuit*,int),nx_after_solve(CKTcircuit*,int);
            if((!h2tran||ns_tr)&&ns_backend)nx_pre(ckt,iterno);
            sc_begin(ckt,iterno);''')
sub('            if(h2tran){h2loadus+=h2now()-h2t;h2loads++;}',r'''            if(h2tran){h2loadus+=h2now()-h2t;h2loads++;}
            if((!h2tran||ns_tr)&&ns_backend&&!error)nx_after_load(ckt,iterno);
            if(h2tran&&!iterno&&ns_tr>=4&&ns_backend&&!error){
                extern int nx_predictor(CKTcircuit*,int);
                int used=nx_predictor(ckt,maxIter);
                if(used<0){
                    ckt->CKTnoncon=0;
                    sc_begin(ckt,0);
                    error=CKTload(ckt);
                    if(!error)nx_after_load(ckt,0);
                }else if(used>0){
                    iterno=used;h2solves+=used;h2loads+=used-1;
                    goto nx_validate_done;
                }
            }''')
sub('            ckt->CKTrhsOld[0] = 0;',r'''            ckt->CKTrhsOld[0] = 0;
            if((!h2tran||ns_tr)&&ns_backend)nx_after_solve(ckt,iterno);''')
sub('        /* build up the lvnim1 array from the lvn array */',r'''        extern int ns_backend,ns_tr;
        extern void nt_change(CKTcircuit*,int);
        if(h2tran)nt_change(ckt,iterno);
        extern int nx_final, nx_final_checks, nx_final_rejects;
        extern int nx_post(CKTcircuit*,int,int);
        if((!h2tran||ns_tr)&&ns_backend){
            iterno+=nx_post(ckt,iterno,maxIter);
nx_validate_done:
            if(nx_final){
                nx_final=0;
                nx_final_checks++;
                /* Device current and iterate guards are necessary only.
                   Re-run the full host test including NEWCONV if enabled. */
                ckt->CKTnoncon=0;
                ckt->CKTnoncon=NIconvTest(ckt);
                if(!ckt->CKTnoncon){
                    ckt->CKTstat->STATnumIter+=iterno;
                    FREE(OldCKTstate0);
                    return OK;
                }
                nx_final_rejects++;
            }
        }
        /* build up the lvnim1 array from the lvn array */''')
sub('            if (iterno > maxIter || (hc_kind && hc_escape(ckt,iterno,maxIter))) {',
'''            extern int ns_reject(CKTcircuit*,int,int,int);
            if (iterno > maxIter || ns_reject(ckt,iterno,maxIter,h2tran) || (hc_kind && hc_escape(ckt,iterno,maxIter))) {''')
write(p,s)
p='maths/KLU/klusmp.c';s=read(p)+r'''
int nx_exact_layout(KLUmatrix *a){
    const KFPlan *p=&kf_p;
    return sp_active&&p->valid&&p->matrix==a&&p->numeric==a->KLUmatrixNumeric&&
        p->symbolic==a->KLUmatrixSymbolic&&!a->KLUmatrixIsComplex&&p->n==126&&
        a->KLUmatrixCommon&&a->KLUmatrixCommon->status==KLU_OK;
}
void nx_publish_solve(KLUmatrix *a,const double *raw,const double *solution){
    if(!nx_exact_layout(a)||a->KLUmatrixN!=126||a->KLUmatrixAp[126]!=758||hg_mode)exit(97);
    memcpy(a->KLUmatrixAx,raw,758*sizeof(double));
    memcpy(a->KLUmatrixIntermediate,raw+758,126*sizeof(double));
    hh_begin_solve(a);
    memcpy(a->KLUmatrixIntermediate,solution,126*sizeof(double));
    hh_after_solve(a);
}
int nx_assert_solve(KLUmatrix *a,const double *raw){
    return memcmp(raw,a->KLUmatrixAx,758*sizeof(double))||
        memcmp(raw+758,hh_b,126*sizeof(double));
}
'''
import reduce
s+=code('reduce.inc').replace('/*INDICES*/',reduce.generate())+'\n'
s+=code('bridge.inc').replace('void nb_plan(',code('guide.inc')+'\nvoid nb_plan(')+'\n'
sub('    if(nb_all==MAP_FAILED)_exit(109);','    if(nb_all==MAP_FAILED)_exit(109);\n    ng_plan(count);')
sub('    nb_root=ns_ix==nb_id;','    nb_root=ns_ix==nb_id;\n    if(ng_map&&atexit(ng_summary))_exit(109);')
write(p,s)
p='spicelib/analysis/ckttrunc.c';s=read(p)
limit='        *timeStep = MIN(2 * *timeStep, timetemp);'
assert s.count(limit)==2
s=s.replace(limit,'        extern double nm_lte;\n        nm_lte=timetemp;\n'+limit,1)
write(p,s)
p='spicelib/analysis/dctran.c';s=read(p)
sub('                errMsg = CKTtrouble(ckt, "Timestep too small");',
    '                if(nt_policy>=7)nt_reintegrate(ckt,1);\n                errMsg = CKTtrouble(ckt, "Timestep too small");')
sub('static int sweep_op(CKTcircuit *c,',code('recover.inc')+'\n'+code('mesh.inc')+'\nstatic int sweep_op(CKTcircuit *c,')
sub('        olddelta=ckt->CKTdelta;','        nt_restrict(ckt);\n        olddelta=ckt->CKTdelta;')
sub('        NIcomCof(ckt);','        nt_start(ckt);\n        NIcomCof(ckt);')
sub('            converged = NIiter(ckt,ckt->CKTtranMaxIter);','            hh_try_max=nt_budget(hh_try_max);\n            converged = NIiter(ckt,ckt->CKTtranMaxIter);')
sub('            hh_it=ckt->CKTstat->STATnumIter-hh_before;','            hh_it=ckt->CKTstat->STATnumIter-hh_before;\n            nt_observe(ckt,converged,hh_it);')
sub('if(getenv("H2_WATCH") && h2badstep>=4','if(!nt_mode && !nt_policy && getenv("H2_WATCH") && h2badstep>=4')
sub('if ((ckt->CKTorder == 1) && (ckt->CKTmaxOrder > 1))','if ((ckt->CKTorder == 1) && (ckt->CKTmaxOrder > 1) && !(nt_attempt&&(nt_mode&1)))')
sub('        historyAccepted(ckt);','        historyAccepted(ckt);\n        extern void ng_record(double,double,int);\n        ng_record(ckt->CKTtime,ckt->CKTfinalTime,ckt->CKTstat->STATrejected);')
sub('                ckt->CKTdelta = newdelta;\n\n#ifdef NDEV',r'''                extern double ng_propose(double,double,double,double,double,double,int);
                double ns_local=nm_propose(ckt,newdelta);
                ns_local=ng_propose(ckt->CKTtime,ckt->CKTfinalTime,ckt->CKTdelta,ns_local,nm_lte,ckt->CKTmaxStep,ckt->CKTorder);
                ckt->CKTdelta = nt_growth(ckt,ns_local);

#ifdef NDEV''')
sub('extern void hh_checkpoint(void)', 'extern void hh_checkpoint(CKTcircuit*)')
sub('&& hh_checkpoint)hh_checkpoint();','&& hh_checkpoint){hh_checkpoint(ckt);nt_snapshot(ckt);}')
sub('    if((first & MODEUIC) || (!guess && !out))return CKTop(c,first,cont,maxiter);',r'''    if(first & MODEUIC)return CKTop(c,first,cont,maxiter);
    if(!guess && !out){
        extern int nb_begin(double*,double*,int,int);
        extern void nb_publish(KLUmatrix*,double*,double*,int,int,int);
        if(c->CKTkluMODE&&nb_begin(c->CKTrhsOld,c->CKTstate0,n,ns)){
            int bp=c->CKTbypass;
            c->CKTbypass=0;c->CKTniState|=NISHOULDREORDER;c->CKTmode=cont;
            int rc=NIiter(c,maxiter);c->CKTbypass=bp;
            if(rc){fprintf(stderr,"NX_GUESS_RETRY %d\n",rc);exit(97);}
            return 0;
        }
        int rc=CKTop(c,first,cont,maxiter);
        if(c->CKTkluMODE)nb_publish(c->CKTmatrix->SMPkluMatrix,c->CKTrhsOld,c->CKTstate0,n,ns,rc);
        return rc;
    }''')
write(p,s)
p='spicelib/devices/bsim4v5/mos5.inc';s=read(p)
assert s.encode('latin1')==P('planOOriginBasevec/mos5.inc').read_bytes()
sub('static H2Mos *h2m;',r'''static H2Mos *h2m;
static int nx_stage_predictor(CKTcircuit*,const H2Mos*,const double*);''')
sub('    double t1=h2now();',r'''    if(!dc&&hh_strict&&hh_shadow&&h2use==2&&nx_stage_predictor(ckt,h,values)){
        sc_saved(ckt,0);return 1;
    }
    double t1=h2now();''')
nodes=re.findall(r'D\[\(H2M\+3\*H2S\+(\d+)\)\*H2T\]=ckt->CKTrhsOld\[(here->\w+)\]',s)
assert [int(a)for a,b in nodes]==list(range(11))
mapping=[f'l->node[i][{a}]={b};'for a,b in nodes]
stamps=P('vdirect_obj/commit-stamps.inc').read_text(encoding='latin1')
seq=re.findall(r'if\(R\[(\d+)\*H2T\]!=0\.\)\*\((.*?)\)\+=R\[',stamps)
assert [int(a) for a,b in seq]==[0,1,4,5,*range(46,50),*range(56,90)]
for j,(_,b)in enumerate(seq):
    if j<4:
        assert b.startswith('ckt->CKTrhs + ')
        v=b.split(' + ')[1]
        val=f'({v}?NZ+{v}-1:-1)'
    else:val=f'nx_target({b},a)'
    mapping.append(f'dst[at][{j}]={val};')
s+='\n'+code('host.inc').replace('/*MAP*/','\n'.join(mapping))+'\n'+code('dispatch.inc')+'\n'
write(p,s)
write('spicelib/devices/bsim4v5/wire2.h',code('wire2.h'))
write('spicelib/devices/bsim4v5/channel.h',code('channel.h'))
for k in ('schema.py','driver.cpp'):
    s=(P('native')/k).read_text(encoding='utf8')
    assert s.count('planO/client')==({'driver.cpp':1,'schema.py':3}[k])
    s=s.replace('planO/client',name+'/client')
    if k=='driver.cpp':
        sub('    if(check)env("H2_KF","2");',r'''    if(check)env("H2_KF","2");
    if(getenv("NS_NOCLONE"))env("H2_GROUP","0");
    if(getenv("NS_NOP"))env("H2_SEED","101");
    if(getenv("NS_WORKERS")){
        int w=atoi(getenv("NS_WORKERS"));ensure(w>=1&&w<=100,"worker count");
        env("H2_CLIENTS",to_string(w));
    }''')
    (tag/k).write_bytes(s.encode('utf8'))
print('INSTALLED',name)
