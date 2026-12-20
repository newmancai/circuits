from pathlib import Path
import sys
sys.path.insert(0,str(Path('sweep').resolve()))
s=Path('sweep/batch.py').read_text().split("if __name__==")[0]
def edit(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
edit("('H2STATS ','SWEEPOP ')", "('H2STATS ','SWEEPOP ','CROSS ','NUMERIC ','DEVICES ','CASEPACK ','SIMD ','TRANSIENT ')")
edit("     if 'H2_GUESS'in local or cards:",'''     local.pop('H2_HISTORY_OUT',None);local.pop('H2_HISTORY_IN',None)
     if 'H2_TRANSFER'in env:
      if j==0:local['H2_HISTORY_OUT']=str(Path(tmp)/'trajectory')
      else:local['H2_HISTORY_IN']=str(Path(tmp)/'trajectory')
     if j<int(env.get('H2_RECORD','0')):local['H2_CSC']=str(dest/(key+'.csc'))
     else:local.pop('H2_CSC',None)
     if 'H2_GUESS'in local or cards or 'H2_HISTORY_IN'in local or 'H2_CHORD'in local:''')
edit("'H2_READY','H2_MOS'","'H2_READY','H2_MOS','H2_CHORD','H2_TRANSFER','H2_HISTORY_IN','H2_HISTORY_OUT','H2_DEVICE_ENABLE','H2_FAST_MODEL','H2_VECTOR'")
edit("  if 'warm'in v",'''  log=(dest/f"test_{v['idx']:03d}.log").read_text(errors='replace')
  for label,key in [('Total iterations','total_iters'),('Transient iterations','tran_iters'),(r'Total analysis time \\(seconds\\)','analysis_s'),('Netlist loading time','load_s'),('Subckt and Param expansion time','expand_s'),('Netlist parsing time','parse_s')]:
   hit=re.search('^'+label+r' = ([-+e0-9.]+)',log,re.M)
   if hit:v[key]=float(hit[1])
  if 'warm'in v''')
exec(compile(s,'ngspice-sweep','exec'))
def run_trials(d,jobs):
 import statistics
 d=Path(d);d.mkdir(exist_ok=True,parents=True)
 (d/'jobs.json').write_text(json.dumps(jobs))
 cache={}
 orders=[]
 for i,(label,params)in enumerate(jobs):
  dest=d/f'{i:03d}--{label}'
  orders.append(dest)
  if not (dest/'result.json').exists():
   data=run(dest,**params)
  else:data=json.loads((dest/'result.json').read_text())
  r=data['runs']
  def tot(k):return sum(v.get(k,0)for v in r)
  print(label,'solves',int(tot('solves')),'warm',int(tot('warm')),'retry',int(tot('retried')),
     'changes',int(tot('accepted_pred')),'LU hits',int(tot('hits')),'exact',int(tot('exact')),
     'miss',int(tot('misses')),'devices',int(tot('mos')),'bypass',int(tot('bypasses')),'avg_load_us',round(tot('load_us')/max(tot('solves'),1),2),flush=True)
  if i==0:check(dest,cache)
 for dest in orders[1:]:check(dest,cache)
 print('FINISHED')
if __name__=='__main__':
 jobs=[]
 def trial(k,c=16,n=100,**extra):
  opts=dict(H2_PREDICT='anchor',**extra)
  jobs.append((k,dict(backend='stats',clients=c,binpath='rec47/coupled',n=n,extra=opts)))
 if sys.argv[2]=='test':
  trial('smoke',1,8,H2_CHORD='4',H2_TRANSFER='0.5',H2_RECORD='2')
  trial('ctrl')
  trial('exact',H2_CHORD='1')
  trial('stale',H2_CHORD='4')
  trial('limited',H2_CHORD='3')
  for coef in ['1','0.25','0.5']:trial('predict'+coef,H2_TRANSFER=coef)
  trial('serial',1,100,H2_TRANSFER='1')
  trial('serialctrl',1)
 elif sys.argv[2]=='data':trial('capture',16,100,H2_RECORD='100')
 else:raise ValueError(sys.argv)
 run_trials(sys.argv[1],jobs)
