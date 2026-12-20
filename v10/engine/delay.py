"""Move BSIM4 instance field materialization to its actual readers.
The Newton history and all matrix and RHS stamps stay eagerly committed."""
from pathlib import Path as P
import re,sys
v=P(sys.argv[1]);stage=P(sys.argv[2])/'ngspice-47/src/spicelib/devices/bsim4v5'
f=stage/'b4v5cvtest.c'
q=f.with_name('hh-'+f.name)
if not q.exists():q.write_bytes(f.read_bytes())
cv=q.read_text(encoding='latin1')
lines=(v/'commit-values.inc').read_text().strip().splitlines()
attrs=set(re.findall(r'here->BSIM4v5\w+',cv))
selected=[x for x in lines if x.split('=')[0] in attrs]
assert 30<len(selected)<70
print('convergence fields',len(selected),'of',len(lines))
sync=r'''
static int hh_dirty,hh_shadow,hh_synced,hh_checks,hh_fast;
static void hh_commit(int full){
    if(!hh_dirty)return;
    const double *values=(const double*)h2m+32+(size_t)h2m->padded*H2P;
    if(full){hh_dirty=0;hh_synced++;}else hh_checks++;
    int at=0;
    for(BSIM4v5model *model=(BSIM4v5model*)h2origin;model;model=BSIM4v5nextModel(model))
        for(BSIM4v5instance *here=BSIM4v5instances(model);here;here=BSIM4v5nextInstance(here)){
            int i=h2ix[at++];
            const double *D=values+H2BASE(i,H2IN);
            if(full){
@ALL@
            }else{
@NEED@
            }
        }
}
void hh_load_fields(int full){hh_commit(full);}
'''.replace('@ALL@','\n'.join(lines)).replace('@NEED@','\n'.join(selected))
wrap=r'''
static int h2model(GENmodel *g,CKTcircuit *c){
    int ok=hh_inner(g,c);
    if(hh_shadow){
        if(ok)hh_dirty=1;
        else hh_commit(1);
    }
    return ok;
}
'''
for file,mark,flag in [('b4v5cvtest.c','BSIM4v5convTest(',0),('b4v5ask.c','BSIM4v5ask(',1)]:
 p=stage/file;a=p.with_name('hh-'+p.name)
 if not a.exists():a.write_bytes(p.read_bytes())
 t=a.read_bytes().decode('latin1')
 if len(sys.argv)>3 and sys.argv[3]=='reset':p.write_bytes(a.read_bytes());continue
 i=t.index('{',t.index(mark))+1
 p.write_bytes((t[:i]+'\n    extern void hh_load_fields(int);\n    hh_load_fields('+str(flag)+');\n'+t[i:]).encode('latin1'))
if len(sys.argv)>3 and sys.argv[3]=='reset':sys.exit(0)
with (v/'prune.py').open('a')as t:
 t.write('\nshadow_sync='+repr(sync)+'\nshadow_wrap='+repr(wrap)+'\n')
 t.write(r'''
upd('        h2dc=getenv(', '        hh_shadow=getenv("H2_SHADOW")?atoi(getenv("H2_SHADOW")):0;\n        h2dc=getenv(')
upd('static void h2mos_summary(void){',r"""extern void hh_report_counts(void);
static void h2mos_summary(void){
    hh_report_counts();""")
vals=(v/'commit-values.inc').read_text().strip()
upd(vals,'if(!hh_shadow){\n'+vals+'\n            }')
upd('static int h2model(GENmodel *parent,',shadow_sync+'\nstatic int hh_inner(GENmodel *parent,')
model+=shadow_wrap+r"""
void hh_report_counts(void){
    fprintf(stderr,"CASEPACK full_sync=%d conv_sync=%d\n",hh_synced,hh_checks);
}
"""
''')
