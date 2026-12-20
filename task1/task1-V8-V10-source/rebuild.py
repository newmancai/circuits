"""Offline audit. Run in an extracted copy with Python 3.9+ and normal assertions."""
import hashlib,sys,os,subprocess
from pathlib import Path as P
os.chdir(P(__file__).resolve().parent)
if not __debug__:sys.exit('Verification requires Python assertions. Remove -O/PYTHONOPTIMIZE.')
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
if P('MANIFEST.sha256').is_file():
    for line in P('MANIFEST.sha256').read_text().splitlines():
        check,name=line.split('  ',1)
        if not P(name).is_file() or sha(P(name))!=check:sys.exit('Digest mismatch '+name)
    print('Entry hashes OK',flush=True)
if '--check' in sys.argv:sys.exit(0)
phases=['report','experiments','detail','panels','adaptive','isolation','extended','backends','shipping','posted']
if P('trajectories/adder.frames.gz').is_file():phases+=['real']
else:print('Source edition without frames. NGSPICE tables retained, replay audit needs the full edition.')
phases+=['study/analyze','dashboard']
for phase in phases:
    print('Recompute',phase,flush=True)
    subprocess.run([sys.executable,phase+'.py'],check=True)
print('PASS all requested checks')
