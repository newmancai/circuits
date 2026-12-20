"""Audit 80-byte live device service records. All times are directly
measured. A group shares one set of CUDA event intervals."""
import re,numpy as np
layout=np.dtype([(x,'<i8')for x in ('post','start','end')]+[(x,'<i4')for x in
'client seq case stage worker width group dirty moved devices'.split()]+[(x,'<f4')for x in 'in kernel out extra'.split()])
assert layout.itemsize==80
def analyze(blob,log,data):
 a=np.frombuffer(blob,dtype=layout)
 assert len(a) and (a['devices']==46).all()
 assert np.all(a['start']>=a['post'])and np.all(a['end']>=a['start'])
 assert a['case'].min()==1 and a['case'].max()==data['n']
 assert a['client'].max()<data['clients']
 iv=np.argsort(a['group'],kind='stable')
 b=a[iv];ids,loc,size=np.unique(b['group'],return_index=True,return_counts=True)
 assert np.array_equal(ids,np.arange(len(ids))) and (size>0).all()
 c=b[loc]
 assert np.array_equal(c['width'],size)
 for field in ['group','start','end','worker','stage','width','in','kernel','out']:
  assert np.array_equal(np.repeat(c[field],size),b[field]),field
 order=np.lexsort((a['case'],a['group']))
 bb=a[order]
 assert np.all((np.diff(bb['group'])!=0)|(np.diff(bb['case'])!=0))
 ordered=a[np.lexsort((a['seq'],a['case']))]
 assert np.all((np.diff(ordered['case'])!=0)|((np.diff(ordered['seq'])==1)&(ordered['post'][1:]>=ordered['end'][:-1])))
 counts=np.bincount(a['case'],minlength=data['n']+1)
 for x in data['runs']:
  if not x.get('retried'):assert counts[x['idx']]==x['success']
 conf=data['extra']
 fixed=int(conf['H2_FIXED']);cap=int(conf['H2_CAP']);cards=int(data['cards'])
 workers=(cards*int(conf.get('H2_STREAMS',1))) or int(conf['H2_STATIONS'])
 assert size.max()<=cap
 assert np.all((c['worker']>=0)&(c['worker']<workers))
 if fixed:assert (a['worker']==a['client']%workers).all()
 device_calls=np.bincount(a['worker'],minlength=workers)
 starts=np.sort(c['start']);ends=np.sort(c['end'])
 span=(ends[-1]-starts[0])*1.e-6
 packed_ms=(c['end']-c['start']).sum()*1.e-6
 x=dict(requests=len(a),groups=len(c),devices=len(a)*46,workers=workers,cap=cap,fixed=fixed,affinity_us=int(conf['H2_AFFINITY']),
   group_mean=len(a)/len(c),group_devices=46*len(a)/len(c),group_p50=np.median(size),group_p95=np.percentile(size,95),
   grouped_request_fraction=float((a['width']>1).mean()),groups_gt1=int((size>1).sum()),reloads=int(a['dirty'].sum()),moves=int(a['moved'].sum()),
   worker_min=int(device_calls.min()),worker_max=int(device_calls.max()),busy_ms_sum=packed_ms,active_span_ms=span,
   worker_fraction=packed_ms/span/workers,worker_cv=device_calls.std()/device_calls.mean())
 assert x['worker_fraction']<=1.0001
 if log:
  if not cards and 'H2_MIX'in conf:
   tallies=np.asarray([list(map(int,g))for g in re.findall(r'SIMD id=\d+ packs=(\d+) active=(\d+) mixed=(\d+) multi=(\d+)',log)])
   assert len(tallies)==workers
   packs,act,mix,lanes=tallies.sum(axis=0)
   assert act==len(a)*46 and 0<=lanes<=act<=8*packs and lanes<=8*mix
   x.update(mixed_vectors=mix,total_vectors=packs,cross_lanes=lanes,cross_fraction=lanes/act,occupancy=act/(8*packs))
  if cards:x.update(streams=int(conf.get('H2_STREAMS',1)))
  if cards and 'H2_FLEET'in conf:
   fleet=int(conf['H2_FLEET']);carry=int(conf['H2_CARRY'])
   locs=re.findall(r'context rank=(\d+) pci=([\da-fA-F:.]+) us=([.\d]+)',log)
   if fleet:
    assert sorted(int(p[0])for p in locs)==list(range(cards))
    assert len({p[1]for p in locs})==cards and 'parallel=1'in log
   reuse=np.r_[False,(np.diff(ordered['case'])==0)&(np.diff(ordered['worker'])==0)]
   assert np.array_equal(ordered['extra'],reuse.astype('f4'))
   assert np.all(ordered[reuse]['dirty']==0)
   assert np.array_equal(np.r_[False,(np.diff(ordered['case'])==0)&(np.diff(ordered['worker'])!=0)],ordered['moved']>0)
   x.update(parallel_start=fleet,carry=carry,state_hit_fraction=reuse.mean(),state_hits=reuse.sum())
  m=re.search(r'ctx_ms=(\S+) all_ms=(\S+)',log)
  last=re.search(r'finished calls=(\d+) groups=(\d+) wall_ms=(\S+)',log)
  if m:x.update(ctx_ms=float(m[1]),startup_ms=float(m[2]))
  if last:
   assert (int(last[1]),int(last[2]))==(len(a),len(c))
   x['service_ms']=float(last[3])
 for k,v in [('wait',(a['start']-a['post'])*.001),('service',(c['end']-c['start'])*.001),('roundtrip',(a['end']-a['post'])*.001),
    ('to_device',c['in']),('math',c['kernel']),('to_host',c['out']),('transfer',c['in']+c['out'])]:
  for n,q in [('p50',50),('p95',95),('p99',99),('max',100)]:x[k+'_'+n+'_us']=np.percentile(v,q)
 return x

def coverage(starts,ends):
 """Integral, in ns, of the union of [start,end) intervals, not thread time."""
 order=np.argsort(starts,kind='stable')
 s=starts[order];e=np.maximum.accumulate(ends[order])
 where=np.flatnonzero(np.r_[True,s[1:]>e[:-1]])
 left=s[where];right=e[np.r_[where[1:]-1,len(s)-1]]
 dur=right-left
 cumulative=np.cumsum(dur)-dur
 def f(t):
  i=np.searchsorted(left,t,side='right')-1
  return np.where(i>=0,cumulative[i]+np.clip(t-left[i],0,dur[i]),0)
 return dur.sum(),f

def overlap(files,v):
 """Trace builds only. Host dispatch to completion, not GPU kernel occupancy.
 CPU sums include concurrently running client threads. A rejected case's
 cold local retry has no service requests and is not in the span traces.
 """
 a=np.frombuffer(files['service.bin'],dtype=layout)
 a=a[np.lexsort((a['seq'],a['case']))]
 serv,area=coverage(a['start'],a['end'])
 bycase=[]
 for i in range(1,v['n']+1):
  rec=np.frombuffer(files['test_%03d.cpu'%i],'<f8,<f8,<i4,<i4')
  assert len(rec)>0 and np.all(rec['f3']==i)
  bycase.append(rec)
 b=np.concatenate(bycase)
 assert len(b)==4*len(a) and (b['f1']>=b['f0']).all()
 t=np.rint(b['f0']*1000).astype(np.int64)
 u=np.rint(b['f1']*1000).astype(np.int64)
 x={'busy_union_ms':serv*1e-6}
 for j,name in enumerate(['cpu','pack','commit','fac','solve']):
  sel=(b['f2']==j if j else np.ones(len(b),dtype=bool))
  left=t[sel];right=u[sel]
  if j:
   assert np.array_equal(b['f3'][sel],a['case'])
   if j==1:assert (right<=a['post']+1).all()
   else:assert (left>=a['end']-1).all()
  denom=(right-left).sum();inter=(area(right)-area(left)).sum()
  assert 0<=inter<=denom and denom>0
  wall,client_area=coverage(left,right)
  x[name+'_sum_ms']=denom*1e-6
  x[name+'_covered']=float(inter/denom)
  x[name+'_wall_ms']=wall*1e-6
  # Integral of the intersection, by inclusion-exclusion.
  allwall=coverage(np.r_[left,a['start']],np.r_[right,a['end']])[0]
  x[name+'_concurrent_ms']=(wall+serv-allwall)*1e-6
 return x
