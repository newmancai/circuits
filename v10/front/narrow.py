"""Optionally save only the active voltage histories of BSIM4v5.
Environment variables are read by child processes, after binding topology."""
from pathlib import Path as P
import sys
d=P(sys.argv[1])/'ngspice-47/src/spicelib/analysis'
p=d/'dctran.c';orig=d/'orig-time.c'
if not orig.exists():orig.write_bytes(p.read_bytes())
a=orig.read_bytes().decode('latin1')
t=P('reuse/time.inc').read_text()
assert a.count(t)==1
def edit(x,y):
 global t
 assert t.count(x)==1,(x,t.count(x))
 t=t.replace(x,y)
edit('static const char *historyOut',r'''static int historyIndex[4096],historyWidth;
static uint32_t historyKey;
static void historyLayout(CKTcircuit *c){
    const char *layout=getenv("H2_LAYOUT");int n=layout?atoi(layout):0;
    if(n==3||n==9){
        int id=CKTtypelook("BSIM4v5");
        int delta[]={1,2,3,4,6,7,8,9,10};
        if(id>=0)for(GENmodel *b=c->CKThead[id];b;b=b->GENnextModel)
            for(GENinstance *e=b->GENinstances;e;e=e->GENnextInstance){
                if(e->GENstate<0||e->GENstate+10>=historyN||historyWidth+n>historyN){
                    historyWidth=0;goto fallback;
                }
                for(int j=0;j<n;j++)historyIndex[historyWidth++]=e->GENstate+delta[j];
            }
    }
fallback:
    if(!historyWidth)for(int j=0;j<historyN;j++)historyIndex[historyWidth++]=j;
    historyStride=1+historyWidth;
    historyKey=2166136261U;
    for(int j=0;j<historyWidth;j++)historyKey=(historyKey^(uint32_t)historyIndex[j])*16777619U;
}
static const char *historyOut''')
edit('accepted_pred=%d recorded=%d\\n",historyCalls,historyFound,historyHit,historyRows','accepted_pred=%d recorded=%d fields=%d\\n",historyCalls,historyFound,historyHit,historyRows,historyWidth')
edit('historyN,historyRows,0','historyN,historyRows,(int)historyKey')
edit('        atexit(historyClose);','        historyLayout(c);\n        atexit(historyClose);')
edit('h[1]==historyN&&h[2]', 'h[1]==historyN&&(uint32_t)h[3]==historyKey&&h[2]')
edit('memcpy(v+1,c->CKTstate0,historyN*8);historyRows++;','for(int j=0;j<historyWidth;j++)v[j+1]=c->CKTstate0[historyIndex[j]];historyRows++;')
edit('for(int i=0;i<historyN;i++){','for(int i=0;i<historyWidth;i++){')
edit('sweepOffset[i]=','sweepOffset[historyIndex[i]]=')
p.write_bytes(a.replace(P('reuse/time.inc').read_text(),t).encode('latin1'))
