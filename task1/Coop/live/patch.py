"""Patch a hash-checked ngspice 47 tree; keep the original executable."""
from pathlib import Path
import sys,tarfile
root=Path(sys.argv[1]).resolve()
def edit(name,replacements):
 path=root/'src'/name
 with tarfile.open('archives/ngspice-47.tar.gz') as z:t=z.extractfile('ngspice-47/src/'+name).read().decode('latin1')
 for target,rep in replacements:
  assert t.count(target)==1,(name,target,t.count(target))
  t=t.replace(target,rep)
 path.write_bytes(t.encode('latin1'))
edit('spicelib/analysis/dctran.c',[
 ('converged = NIiter(ckt,ckt->CKTtranMaxIter);',r'''{
            extern int h2tran,h2steps,h2badstep;
            extern double h2nitime,h2now(void);
            double t=h2now();h2tran=1;
            converged = NIiter(ckt,ckt->CKTtranMaxIter);
            h2tran=0;h2steps++;h2badstep+=(converged!=0);h2nitime+=h2now()-t;
        }'''),
 ('ckt->CKTstat->STATaccepted ++;','ckt->CKTstat->STATaccepted ++; {extern int h2accepted;h2accepted++;}')])
dc=root/'src/spicelib/analysis/dctran.c'
p=dc.read_bytes();q=b'ckt->CKTstat->STATrejected ++;';assert p.count(q)==2
dc.write_bytes(p.replace(q,q+b' {extern int h2rejected;h2rejected++;}'))
edit('maths/ni/niiter.c',[
 ('static int msgcount = 0;',Path('live/live.inc').read_text()+'\nstatic int msgcount = 0;'),
 ('    int iterno = 0;','    int iterno = 0;\n    double h2t=0.;int h2served=0,h2order=0;\n    if(h2tran)h2setup();'),
 ('            error = CKTload(ckt);','''            if(h2tran)h2t=h2now();
            error = CKTload(ckt);
            if(h2tran){h2loadus+=h2now()-h2t;h2loads++;}'''),
 ('            if (ckt->CKTniState & NISHOULDREORDER) {','''            h2order=!!(ckt->CKTniState & NISHOULDREORDER);h2served=0;
            if(h2tran){
                h2reorders+=h2order;
                if(!h2order&&h2slot){
                    h2t=h2now();h2served=h2try(ckt);h2rpcus+=h2now()-h2t;
                }
                h2t=h2now();
            }
            if(h2served){error=0;}
            else if (ckt->CKTniState & NISHOULDREORDER) {'''),
 ('            /* moved it to here','''            if(h2tran&&!h2served){
                h2facus+=h2now()-h2t;
                if(!h2order)h2dump(ckt);
            }
            /* moved it to here'''),
 ('            SMPsolve(ckt->CKTmatrix, ckt->CKTrhs, ckt->CKTrhsSpare);','''            if(!h2served){
                if(h2tran)h2t=h2now();
                SMPsolve(ckt->CKTmatrix, ckt->CKTrhs, ckt->CKTrhsSpare);
                if(h2tran)h2solveus+=h2now()-h2t;
            }
            if(h2tran)h2solves++;''')])
