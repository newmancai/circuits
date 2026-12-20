from pathlib import Path as P
s=P('fork47/ngspice-47/src')
def patch(path,a,b):
 p=s/path;t=p.read_bytes().decode('latin1')
 if t.count(a)!=1:raise ValueError((path,a,t.count(a)))
 p.write_bytes(t.replace(a,b).encode('latin1'))
a='static void master_f(const char *file){'
patch('fork.inc',a,P('stages/gate.inc').read_text()+'\n'+a)
a='    group_plan(n,cpus);'
patch('fork.inc',a,a+'\n    if(getoption_f("H2_STAGE_FIFO",0)){live_run(n,cpus);return;}')
a='    hh_latest=hh_seen;'
patch('maths/KLU/klusmp.c',a,a+'\n    extern void stages_point(void);\n    stages_point();')
