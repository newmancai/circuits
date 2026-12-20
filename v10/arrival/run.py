"""Synthetic readiness schedules on original Public100 inputs.
The workload includes input lowering, launch, waveform output and shutdown.
All reference work occurs after the last batch, outside measured intervals."""
from pathlib import Path as P
import json,csv,random,sys,os,socket,statistics
sys.path[:0]=[str(P(x).resolve())for x in ('portable','devices5')]
import compare100 as u
from scheduler import configure
modes=dict(all=lambda j:0,burst=lambda j:j//20*65000000,stagger=lambda j:j*2500000,
           waves=lambda j:j//20*400000000,spread=lambda j:j*20000000)
def runtime(timing):
 offsets=[modes[timing](j)for j in range(100)]
 values=''.join(str(v)+'\n'for v in offsets)
 # Use the exact same readiness vector in the native and forked dispatchers.
 c=u.h.c
 c.edit("and timing in ('all','stagger','burst','mixed')","and timing in ('all','stagger','burst','mixed','waves','spread','train','groups')")
 c.edit("  if timing=='all':return 0.",'  return _arrivals[j] * 1.e-6')
 c._arrivals=offsets
 configure(c)
 src=P('front/run.py').read_text().split('def jobs(')[0]
 def patch(a,b):
  nonlocal src
  assert src.count(a)==1,a
  src=src.replace(a,b)
 patch("route='dynamic',timing='all'",'''route='static' if extra.get('H2_STRIPE')=='1' else 'dynamic',timing=_timing''')
 patch(' begin=ns()\n rows=prepare',""" begin=ns()
 env['H2_BASE_NS']=str(begin)
 (dest/'release.ns').write_text(_values)
 rows=prepare""")
 patch('   runs.append(dict(idx=j,','   target=_arrivals[j-1]*1.e-6\n   runs.append(dict(idx=j,')
 patch('arrival_ms=0.,','arrival_ms=target,')
 patch('queue_ms=(start-begin)*1e-6,','queue_ms=(start-begin)*1e-6-target,')
 patch('response_ms=(end-begin)*1e-6,','response_ms=(end-begin)*1e-6-target,')
 u.h._timing=timing;u.h._arrivals=offsets;u.h._values=values
 exec(compile(src,'release-gate','exec'),vars(u.h))
 assert u.h.native is c.run
 u.fast.patch()
 return offsets
def choices(timing):
 table=u.variants('arrival1',16)
 opts={k:table[k]for k in ('stock','kf','stripe')}
 opts['stock']['timing']=timing
 def path(k,g=0,fixed=0):
  cfg=dict(H2_VECTOR=3 if g else 2,H2_MIX=0,H2_HOLD=0,H2_AFFINITY=0,H2_CAP=8,H2_FIXED=fixed,
           H2_STREAMS=2 if g else 1,H2_STATIONS=8,H2_MB_SPIN=0,H2_SPANS=0,H2_BEGIN=2)
  if g:cfg.update(H2_FLEET=0,H2_CARRY=1)
  opts[k]=dict(backend='stats',binpath='fleet1/client',extra={a:str(b) for a,b in cfg.items()},
     route='dynamic',cards=g,service='fleet1/broker',timing=timing)
 path('local')
 for g in (1,2,4,8):
  path(f'wire{g}',g)
  if g>1:path(f'fixed{g}',g,1)
 return opts
def main(d,timing,kind='full',reps='3'):
 d=P(d);d.mkdir(exist_ok=True)
 assert len(os.sched_getaffinity(0))==16 and 1<=int(reps)<=25
 offsets=runtime(timing)
 (d/'arrival.json').write_text(json.dumps(dict(mode=timing,release_ns=offsets)))
 rng=random.Random(15078+sum(map(ord,timing+socket.gethostname())))
 options=choices(timing)
 names=dict(full=list(options),cpu=['stock','stripe','kf'],quick=['stock','stripe','kf','local','wire1']).get(kind,kind.split(','))
 assert 'stock'in names and len(set(names))==len(names)
 jobs=[]
 for i in range(int(reps)):
  q=names.copy();rng.shuffle(q)
  jobs.extend((k,dict(n=100,clients=16,**options[k]))for k in q)
 (d/'jobs.json').write_text(json.dumps(jobs,indent=1))
 work=[]
 for i,(k,p)in enumerate(jobs):
  path=d/f'{i:03d}--{k}'
  out=u.h.batch(path,**p)
  assert out['timing']==timing
  for j,x in enumerate(out['runs']):
   want=offsets[j]*1e-6
   assert x['idx']==j+1 and x['arrival_ms']==want and x['queue_ms']>=0. and x['start_ms']>=want
   assert x['end_ms']<=out['full_ms'] and abs(x['end_ms']-x['response_ms']-want)<1.e-7
   if k=='stripe':assert x['slot']==j%16
  work.append((k,path))
 u.report(d,work)
 for r in csv.DictReader((d/'summary.csv').open()):
  if r['experiment']in ('kf','stripe','stock'):assert r['exact']=='100'
 print('RELEASE_OK',flush=True)
if __name__=='__main__':main(*sys.argv[1:])
