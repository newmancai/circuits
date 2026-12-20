"""Rebuild the specialization constants from device input fields in row 1."""
import sys,struct,json,numpy as np
from pathlib import Path as P
from summary import load
def main():
 log=sys.argv[1]
 j,f,*_=next(load(P(log)))
 assert j==1 and f.shape==(46,238)
 record={str(k):float(a[0]) for k,a in enumerate(f.T) if np.array_equal(a.view('<u8'),np.broadcast_to(a.view('<u8')[0],a.shape)) and np.isfinite(a[0])}
 if len(sys.argv)>2:
  with P(sys.argv[2]).open('x',encoding='utf8')as out:out.write(json.dumps(record,indent=1)+'\n')
 else:
  base=json.loads(P('fieldlab/calibration.json').read_text(encoding='utf8'))
  assert record.keys()==base.keys()
  for k,x in record.items():assert struct.pack('<d',x)==struct.pack('<d',base[k])
 print('verified calibration',j,len(record))
if __name__=='__main__':main()
