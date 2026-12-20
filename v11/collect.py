"""Validate completed runs. --complete requires both full and smaller controls."""
import argparse, pathlib, shutil
from audit import audit
from run import w
p=argparse.ArgumentParser()
p.add_argument('dest',type=pathlib.Path)
p.add_argument('--complete',action='store_true')
args=p.parse_args()
expected={'ref','g10','shared10','serial'}
for prefix,rounds,kinds in [('s',3,'static fifo cells'),('m',3,'stock shared local solo ready hold'),
                          ('b',3,'stock solo greedy compact'),('f',2,'cpu gpu'),
                          ('q',3,'static fifo cells gstatic gfifo gcells')]:
    expected.update(f'{prefix}{i}-{m}' for i in range(1,rounds+1) for m in kinds.split())
found={k.parent.name for k in (w/'runs').glob('*/run.json')}
if args.complete and expected-found:raise ValueError('missing '+str(sorted(expected-found)))
labels=sorted(expected&found)
audit('ref',labels,args.dest)
for h in w.glob('build*.sha256'):shutil.copyfile(h,args.dest/h.name)
print('runs',len(labels),'pending',len(expected-found))
