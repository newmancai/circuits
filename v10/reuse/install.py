from pathlib import Path
import sys,tarfile
d=Path(sys.argv[1])/'ngspice-47/src'
def edit(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
p=d/'spicelib/analysis/dctran.c'
s=p.read_bytes().decode('latin1')
edit('static int sweep_op(',Path('reuse/time.inc').read_text()+'\nstatic int sweep_op(')
edit('    error = CKTaccept(ckt);','    error = CKTaccept(ckt);\n    if(!error)historyAccepted(ckt);')
edit('            double t=h2now();h2tran=1;','            double t=h2now();h2tran=1;historyPropose(ckt);')
p.write_bytes(s.encode('latin1'))
p=d/'maths/ni/niiter.c';s=p.read_bytes().decode('latin1')
edit('static int msgcount = 0;',Path('reuse/chord.inc').read_text()+'\nstatic int msgcount = 0;')
edit('                if(!h2order&&h2slot){','''                h2served=tryChord(ckt,h2order);
                if(!h2order&&!h2served&&h2slot){''')
p.write_bytes(s.encode('latin1'))
f='spicelib/devices/bsim4v5/b4v5ld.c'
with tarfile.open('archives/ngspice-47.tar.gz')as z:s=z.extractfile('ngspice-47/src/'+f).read().decode('latin1').replace('\r\n','\n')
edit('int\nBSIM4v5load(','''extern int h2tran,sweepGuide;
extern double sweepOffset[4096];
extern long long sweepMosCalls,sweepMosBypassed,sweepMosPred;
int
BSIM4v5load(''')
edit('          Check = Check1 = Check2 = 1;',r'''          if(h2tran){sweepMosCalls++;sweepMosPred+=!!(ckt->CKTmode&MODEINITPRED);}
          Check = Check1 = Check2 = 1;''')
edit('ByPass = 1;', 'ByPass = 1; if(h2tran)sweepMosBypassed++;')
j=s.index('if ((ckt->CKTmode & MODEINITPRED))')
a=s.index(';',s.index('-(xfact * (*(ckt->CKTstate2 + here->BSIM4v5qdef)))',j))+1
s=s[:a]+''' 
              if(h2tran&&sweepGuide){
'''+''.join('                  '+key+'+=sweepOffset[here->BSIM4v5'+key+'];\n' for key in 'vds vgs vges vgms vbs vdbs vsbs vses vdes'.split())+'''              }
'''+s[a:]
(d/f).write_bytes(s.encode('latin1'))
