"""Preflight for voluntary exclusive benchmark use. Allow time for a
previously exited context to be released by the driver."""
import sys,subprocess,time,os
visible=os.environ['CUDA_VISIBLE_DEVICES']
for j in range(6):
    p=subprocess.check_output(['nvidia-smi','-i',visible,'--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],text=True)
    utilization=[list(map(int,x.split(',')))for x in p.strip().splitlines()]
    if len(utilization)==len(visible.split(',')) and not any(a or b for a,b in utilization):sys.exit(0)
    if j<5:time.sleep(1)
print('busy, skip',visible,utilization)
sys.exit(4)
