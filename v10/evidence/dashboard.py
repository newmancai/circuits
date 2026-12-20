"""Export a self-contained local view. Uses only the core evidence waves."""
from pathlib import Path as P
import csv,json,sys,tarfile,re,hashlib
sys.path.insert(0,str(P('sweep').resolve()))
from waves import text
def records(n,cols,gate=lambda r:True):
 def cast(x):
  if x is None or x=='':return None
  try:return float(x)
  except ValueError:return x
 return [{k:cast(r[k])for k in cols.split()}for r in csv.DictReader(open('proof/'+n+'.csv',encoding='utf8')) if gate(r)]
def waveforms():
 read=lambda n:list(csv.DictReader(open('proof/'+n+'.csv',encoding='utf8')))
 h=[x for x in read('ng_snap_samples')if x['host']=='g0010' and x['experiment']=='snapshot']
 assert len(h)==100
 bundle=tarfile.open('g0010-snapD.tgz')
 stock=next(x['trial']for x in read('ng_snap_runs')if x['host']=='g0010'and x['experiment']=='stock')
 result=[]
 for x in sorted(h,key=lambda x:int(x['idx'])):
  k='test_%03d_tran.out'%int(x['idx'])
  def fetch(tr):return bundle.extractfile('snapD/'+tr+'/'+k).read()
  b=fetch(x['trial']);ref=fetch(stock)
  assert b==ref and hashlib.sha256(b).hexdigest()==x['sha']
  alt=(P('publicsrc/task2/golden')/k).read_bytes()
  def columns(source):
   t,u,v=text(source)
   return [[round(a*1e6,9)for a in t],u,v]
  result.append([columns(b),columns(alt)])
 return result
def main():
 stages='case n stored nnz policy shape_lu fill_stored shape_levels io_cpu_best proxy_cpu_best io_cpu_best_by'
 cols=stages+' '+' '.join(key+'_'+metric for key in ['lu1','lu2','lu4','lu8','dss_best','our_best']for metric in ['io','proxy','resident'])
 summary='experiment reps full_ms throughput response_ms_p99 queue_ms_p95 native_exact official native_lt_1mv native_uniform_lt_1mv archive_lt_1mv lo hi q1 q3'
 data=dict(lu=records('release9',cols),op=records('operator_summary','case backend raw indexed io'),snap=records('ng_snap_summary',summary),
      late=records('ng_late_summary',summary),wire=records('ng_wire_summary',summary+' startup_ms teardown_ms transfer_p50_us math_p50_us group_devices wait_p95_us'),
      waves=waveforms(),ratio=records('ng_ratios_summary','kind method full_ms worst_exact'))
 code=P('evidence/view.html').read_text(encoding='utf8')
 assert code.count('@@DATA@@')==1
 data_raw=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('</','<\\/')
 P('results.html').write_bytes(code.replace('@@DATA@@',data_raw).encode())
 print('saved results.html',len(data_raw),'data characters')
if __name__=='__main__':main()
