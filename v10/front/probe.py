"""Ground truth for pre-setup bindings only. No waveform values are used."""
from pathlib import Path
import os,sys,subprocess as sp,concurrent.futures as cf
v=Path(sys.argv[1]).resolve()
d=Path(sys.argv[2]).resolve()
src=Path(sys.argv[3]).resolve()
def job(i):
 name=f'{i:03d}.sp'
 env=dict(os.environ,H2_BIND_OUT=str(d/f'{name}.tsv'),OMP_NUM_THREADS='1')
 with (d/(name+'.log')).open('w') as f:
  a=sp.run([str(v/'client'),'-b','-n','-r',str(d/(name+'.unused')),name],env=env,cwd=src,stdout=f,stderr=sp.STDOUT)
 assert a.returncode==0,(i,a.returncode)
 assert len((d/(name+'.tsv')).read_text().splitlines())==50
with cf.ThreadPoolExecutor(8) as pool:list(pool.map(job,range(1,101)))
print('FINISHED')
