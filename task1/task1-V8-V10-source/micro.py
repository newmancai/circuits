"""Instrument only after the normal solve and correctness validation."""
from pathlib import Path
import sys
dst=Path(sys.argv[1])
solver=Path('solver.cu').read_text()
test=Path('test.inc').read_text()
assert solver.count('#include "engine.cuh"')==1 and test.count('engine.probe(a,m,b,x);verify();')==1
(dst/'probe.cu').write_text(solver.replace('#include "engine.cuh"','#include "engine.cuh"\n#include "micro.cuh"'))
(dst/'test.inc').write_text(test.replace('engine.probe(a,m,b,x);verify();','engine.probe(a,m,b,x);verify();\n    comparePanels(engine);'))
