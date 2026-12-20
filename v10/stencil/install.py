from pathlib import Path as P
import sys,json
def install(s,kind,active):
    def patch(a,b):
        nonlocal s
        if s.count(a)!=1:raise ValueError((a,s.count(a)))
        s=s.replace(a,b)
    if kind=='observe':
        a='static int hh_inner(GENmodel *parent,CKTcircuit *ckt){'
        src=P('stencil/observe.inc').read_text().replace('__ACTIVE__',','.join(map(str,active)))
        patch(a,src+'\n'+a)
        a='            int start=here->BSIM4v5states;'
        patch(a,a+'\n            sc_inputs(h,ckt,start,D,dc);')
        a='            ckt->CKTnoncon+=(int)R[H2W*H2T];'
        patch(a,a+'\n            sc_outputs(R,i,dc);')
    elif kind in ('state','pairs'):
        a='static int hh_inner(GENmodel *parent,CKTcircuit *ckt){'
        patch(a,P('stencil/state.inc').read_text()+'\n'+a)
        a='    int fresh=!h2m;'
        patch(a,a+'''
    int keep=sc_allow&&sc_old==dc&&!fresh&&!h2resync&&hh_strict&&h2use==2;
    sc_allow=0;
    if(keep)sc_hits++;''')
        a='            for(int j=0;j<11;j++)D[(H2M+j)*H2T]=ckt->CKTstate0[start+j];'
        b='            if(h->CKTmode&(MODEINITPRED|MODEINITTRAN)){'
        block=s[s.index(a):s.index(b,s.index(a))]
        assert block.count('D[')==3
        patch(block,'''            if(keep){
                if(sc_check)sc_validate(D,ckt,start,dc);
            }else{
'''+block+'''            }
''')
        a='            for(int j=0;j<H2IN;j++)D[j*H2T]=D[j*H2T+(k-i)];'
        patch(a,'''            if((sc_mode&4)&&hh_strict&&h2use==2&&!fresh&&!h2resync){
                /* All lanes are independent. The inactive replicas ran the
                   exact same device function. Copy new fields only. */
                int lo=keep?H2M+3*H2S:H2M;
                for(int j=lo;j<H2IN;j++)D[j*H2T]=D[j*H2T+(k-i)];
                sc_pads++;
                if(sc_check)for(int j=0;j<lo;j++)sc_assert_same(D+j*H2T,D+j*H2T+(k-i));
            }else{
'''+a+'''
            }''')
        a='    h2exec++;h2commitus+=h2now()-t2;'
        patch(a,'    if(hh_strict&&h2use==2)sc_saved(ckt,dc);\n'+a)
        if kind=='pairs':
            import runpy
            s=runpy.run_path('stencil/pairs.py')['fuse'](s)
    else: raise ValueError(kind)
    return s
if __name__=='__main__':
    root=P(sys.argv[1]);kind=sys.argv[2]
    with (root/'prune.py').open('a')as f:
        f.write("\nimport runpy,json\nmodel=runpy.run_path('stencil/install.py')['install'](model,"+repr(kind)+",json.loads((v/'active.json').read_text()))\n")
