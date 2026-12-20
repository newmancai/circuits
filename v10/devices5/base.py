"""Materialize the transient BSIM4 4.5 model using the same source transformer.
All constants and model code come from the hash-locked NGSPICE 47 tree."""
from pathlib import Path
import sys,json
s=Path('devices/project.py').read_text()
s=s.replace("prev.append(instr=='ifndef')","prev.append((instr=='ifndef')!=(sym=='NEWCONV'))")
s=s.replace('4v7','4v5').replace('bsim4SizeDependParam','bsim4v5SizeDependParam')
s=s.replace("poly=between(ref,'int BSIM4v5polyDepletion(\\n','\\n#ifdef USE_OMP\\nvoid BSIM4v5LoadRhsMat')","poly=ref[ref.index('int BSIM4v5polyDepletion(\\n'):]")
s=s.replace("between(ref,'#define MAX_EXPL','#ifdef USE_OMP')","between(ref,'#define MAX_EXP 5.834617425e14','#ifdef USE_OMP')")
s=s.replace("body=body.replace('CONSTvt0'", """body=body.replace('switch(model->BSIM4v5capMod)','switch((int)model->BSIM4v5capMod)')
body=body.replace('CONSTvt0'""")
exec(compile(s,'model45','exec'))
(out/'layout.json').write_text(json.dumps(dict(fixed=fixed,mut=mut,old=old,dest=dest,states=states)))
(out/'body.inc').write_text(body)
