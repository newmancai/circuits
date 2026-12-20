from pathlib import Path as P
import sys,io,json,csv,tarfile,statistics as st,hashlib
sys.path.insert(0,str(P('publicbench').resolve()))
from tables import perrun,csvout,digestg,sha
allruns=[];seen={}
for h in ['g0010','g0011']:
 with tarfile.open(h+'-thinconfirm.tgz')as z:
  def read(f):return z.extractfile('thinconfirm/'+f).read()
  plan=json.loads(read('manifest.json'))
  assert h==plan['host'] and len(plan['cpus'])==16 and b'VERIFIED n=4960 cols=1'in read('verify.log')
  ref=plan['input']
  assert ref['case']=='add32'and ref['source_sha']==sha((P('publicsrc/task1')/ref['input']).read_bytes())
  rows=list(csv.DictReader(io.StringIO(read('process.csv').decode())))
  assert len(rows)==len(plan['jobs'])
  for j,(x,(k,exe,nt,mode,opt,r)) in enumerate(zip(rows,plan['jobs'])):
   assert (k,int(r),h,mode)==(x['method'],int(x['round']),x['host'],x['tag'])
   f=x['file'];b=read(f);assert sha(b)==x['sha256']
   s=b.decode(errors='replace')
   cpu=exe=='./cpu'
   paired=k not in ('scaled','perturb')
   test=perrun(s,'cpu' if cpu else 'lu',0,nt,paired=paired)
   assert test['valid'] and abs(test['io']-float(x['io']))<=.000001
   if not cpu:
    sig=(x['perm'],x['plan'])
    assert seen.setdefault(mode,sig)==sig
    if opt and k!='baseline':
     assert 'thin_fallback=0'in s and 'stripe depth=' in s
    else:assert 'stripe depth='not in s
    assert test['corrections']==test['above']==0
   allruns.append(dict(host=h,method=k,mode=mode,cards=int(not cpu),round=r,wall_s=float(x['wall_s']),perm=x.get('perm'),plan=x.get('plan'),file=f,sha256=x['sha256'],app=x['app'],**test))
csvout('proof/add32_process.csv',allruns)
summary=digestg(allruns,['method','cards','mode'])
csvout('proof/add32_summary.csv',summary)
for x in sorted(summary,key=lambda t:t['io']):
 if x['cards']or x['method']=='split14':print(x['method'],x['passed'],'io',x['io'],'us',x['io']*1000,'eta',x['eta'],'rel2',x['rel2'])
