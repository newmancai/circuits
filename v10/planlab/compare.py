"""End-to-end comparisons for guarded symbolic specialization."""
from pathlib import Path as P
import os,csv,json,sys,socket,random,copy
sys.path.insert(0,str(P('portable').resolve()))
import compare100 as u
def choices():
 choices=u.variants('cohort1',16)
 for k in ('kf','snapshot'):
  choices['model'+('DC'if k=='snapshot'else '')]=u.variants('field3',16)[k]
 for b in 'ABCDEFGHIJKLMNOPQRSTUV':
  for suffix,key in (('','kf'),('check','checkKF'),('DC','snapshot'),('DCcheck','snapshotCheck')):
   cfg=u.variants('plan'+b,16)[key]
   choices[b+suffix+'off']=copy.deepcopy(cfg)
   cfg['extra']['H2_COMPILE']='1'
   choices[b+suffix]=cfg
   omit=copy.deepcopy(cfg)
   omit['extra']['H2_TRISOLVE']='0'
   choices[b+suffix+'fac']=omit
   for lane in ('calls','mask','shuffle'):
    layout=copy.deepcopy(cfg)
    layout['extra']['H2_LANES']=lane
    choices[b+suffix+lane]=layout
   if b in 'HJLMNOPQRSTUV':
    for stage,win,quant,o in [('flow',0,0,0),('split',100,0,0),('tail',48,0,0),('slice',100,32,0),('tail32',48,32,0),
          ('tail16',48,16,0),('tail8',48,8,0),('wide16',100,16,0),('time3',48,-3000,0),('time6',48,-6000,0),
          ('oldest',48,16,3),('short',48,16,1),('last',32,16,0),('last8',32,8,0),('steady',64,16,0)]:
     p=copy.deepcopy(cfg)
     p['extra'].update(H2_STAGE_FIFO='1',H2_STRIDE=str(quant),H2_WINDOW=str(win),H2_ORDER=str(o))
     choices[('' if b=='H'else b)+stage+suffix]=p
     if b=='N' and stage in ('tail','flow'):
      for bits in range(8):
       c=copy.deepcopy(p);c['extra']['H2_STENCIL']=str(bits)
       choices[stage+str(bits)+'s'+suffix]=c
     if b in 'OPQRSTUV' and stage in ('tail','flow'):
      for bits in (0,2,7,8,10,15):
       c=copy.deepcopy(p);c['extra']['H2_STENCIL']=str(bits)
       choices[('' if b=='O'else b)+stage+str(bits)+'p'+suffix]=c
 for name,key,flags in [
   ('opFull','ODC',{}),('opBare','O',{}),
   ('opSeed','O',dict(H2_SEED=101)),
   ('opDirect','O',dict(H2_BRANCH=5)),
   ('opLocal','O',dict(H2_BRANCH=17,H2_NEWTON_GUARD=2)),
   ('opPeer','O',dict(H2_BRANCH=19,H2_NEWTON_GUARD=2)),
   ('opGuard','O',dict(H2_BRANCH=19,H2_NEWTON_GUARD=1)),
   ('opWarm','O',dict(H2_PREDICT='anchor')),
   ('opWarmStrict','O',dict(H2_PREDICT='anchor',H2_TRAN_TRY=16,H2_TRUST=10))]:
  p=copy.deepcopy(choices[key]);p['extra'].update(H2_STENCIL='15')
  p['extra'].update({k:str(v)for k,v in flags.items()});choices[name]=p
 return choices
def main(d,mode='check',r='1'):
 d=P(d);d.mkdir(exist_ok=True)
 runs=dict(check='stock kf Acheck Bcheck Icheck IDCcheck A B I IDC snapshot',
           core='stock kf Aoff A B snapshot ADC BDC model modelDC I IDC',
           mini='stock A Acheck')
 names=runs.get(mode,mode.replace(',',' ')).split()
 assert 'stock'in names and len(set(names))==len(names)
 jobs=[];opts=choices()
 assert len(os.sched_getaffinity(0))==16
 rng=random.Random(147005+sum(map(ord,socket.gethostname())))
 for _ in range(int(r)):
  q=names.copy();rng.shuffle(q)
  jobs.extend((k,dict(n=100,clients=16,**opts[k]))for k in q)
 (d/'jobs.json').write_text(json.dumps(jobs,indent=1))
 u.fast.patch();order=[]
 for i,(k,t)in enumerate(jobs):
  sub=d/f'{i:03d}--{k}'
  record=u.h.batch(sub,**t);rows=record['runs']
  if t.get('extra',{}).get('H2_STAGE_FIFO'):
   a,=[s for s in (sub/'master.log').read_text(errors='ignore').splitlines()if s.startswith('SCHEDULE ')]
   span={k:int(v)for k,v in [x.split('=')for x in a.split()[1:]]}
   assert span['rows']==100 and span['peak']==16 and 16<=span['alive']<=100
   assert span['spent_ns']<=16*span['interval_ns']
   assert sum(x.get('schedule_cuts',0)for x in rows)==span['cuts']
   (sub/'schedule.json').write_text(json.dumps(span))
   print('RUNNABLE',k,span,'mean free lane time',round((span['interval_ns']-span['spent_ns']/16)*1.e-6,4),flush=True)
  if t.get('extra',{}).get('H2_COMPILE')=='1':
   # For the audit counters in a DC child, its fork parent already recorded
   # the pre-fork work. The non-snapshot path counts every call exactly once.
   def total(name):return int(sum(a.get(name,0) for a in rows))
   execs=total('schedule_exec');success=total('schedule_ok')
   assert 0<success<=execs<=total('plan_calls') and success<=total('plan_hits')
   if 'check'in k:
    assert total('plan_shadow')==total('plan_hits')
    if total('schedule_solve'):assert total('schedule_compared')==total('schedule_solve')
   print('COVER',k,execs,success,total('plan_calls'),total('plan_hits'),total('plan_shadow'),flush=True)
  order.append((k,sub))
 u.report(d,order)
 for row in csv.DictReader((d/'summary.csv').open()):
  if row['experiment'].startswith('op') and row['experiment'] not in ('opFull','opBare'):continue
  assert row['script']=='100',row
  if row['experiment']!='share':assert row['exact']=='100',row
 print('PLAN_TESTED',flush=True)
if __name__=='__main__':main(*sys.argv[1:])
