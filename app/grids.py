"""After timing, compare Public100 with the archive and with the strict mode."""
import sys,csv
from pathlib import Path
from statistics import median
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'task1/Coop/live'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v10/sweep'))
import waves
out,base=map(Path,sys.argv[1:])
with (out/'grid.csv').open('w',newline='')as f:
    wr=csv.writer(f)
    wr.writerow(['mode','reference','dual_pass','n','median_mae_V','median_uniform_mae_V','max_peak_V'])
    for method in ('public','public_fast'):
        for ref,folder in (('archive',base/'golden'),('strict',out/'public_0')):
            nums=[]
            for i in range(1,101):
                name=f'test_{i:03d}_tran.out'
                nums.append(waves.metrics((folder/name).read_bytes(),(out/(method+'_0')/name).read_bytes()))
            passed=sum(t['mae']<.001 and t['uniform_mae']<.001 and min(t['corr'],t['uniform_corr'])>.9 for t in nums)
            wr.writerow([method,ref,passed,len(nums),median(t['mae']for t in nums),median(t['uniform_mae']for t in nums),max(t['peak']for t in nums)])
