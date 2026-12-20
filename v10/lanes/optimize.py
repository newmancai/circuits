"""Learn a program-to-lane assignment on the first row.
Each trace event is an invocation number and a transcendental site. The cost
is one for every nonempty vector packet. Variant mask adds a penalty for
partially active packets. The optimizer never reads an output waveform."""
import struct,sys,tarfile,json,csv,collections,random,statistics as st
from pathlib import Path as P
MASK=(1<<46)-1
def by_row(path):
 with tarfile.open(path,'r:gz')as z:
  ix={P(e.name).name:e for e in z if '--kf/'in e.name and (e.name.endswith('.bin')or e.name.endswith('result.json'))}
  records=json.loads(z.extractfile(ix['result.json']).read())['runs']
  assert len(records)==100
  for i,x in enumerate(records,1):
   assert i==x['idx']and x['accepted_eta']<=1e-10
   yield i,z.extractfile(ix['sites_%d.bin'%x['schedule_logid']]).read()
def events(raw):
 ptr=0
 while ptr<len(raw):
  dc,n=struct.unpack_from('<ii',raw,ptr);ptr+=8
  assert dc in (0,1)and n>0
  for code in struct.unpack_from('<%dQ'%n,raw,ptr):
   idx=code>>48;mask=code&MASK
   assert mask and idx>0 and idx<16384
   yield dc,int(idx>=8192),mask
  ptr+=n*8
 assert ptr==len(raw)
def learn(raw):
 # An integer bitset for each device across the first trace only.
 scans=[m for dc,k,m in events(raw) if m!=MASK]
 bufs=[bytearray((len(scans)+7)//8)for _ in range(46)]
 for i,m in enumerate(scans):
  byte=i//8;flag=1<<(i%8)
  while m:
   f=m&-m;m-=f;bufs[f.bit_length()-1][byte]|=flag
 seen=[int.from_bytes(b,'little')for b in bufs]
 def objective(a,kind):
  if kind=='calls':return a[0].bit_count()
  return 2*a[0].bit_count()-a[1].bit_count()
 def minus(groups):
  any_=0;all_=-1
  for i in groups:any_|=seen[i];all_&=seen[i]
  return any_,all_
 def append(r,k,kind):return objective((r[0]|seen[k],r[1]&seen[k]),kind)
 def optimize(start,kind):
  chunks=[start[:16],start[16:32],start[32:]]
  while True:
   scores=[objective(minus(q),kind)for q in chunks]
   excl={i:minus(j for j in group if j!=i)for group in chunks for i in group}
   best=0;arg=None
   for a,b in ((0,1),(0,2),(1,2)):
    for j,x in enumerate(chunks[a]):
     for k,y in enumerate(chunks[b]):
      gain=scores[a]+scores[b]-append(excl[x],y,kind)-append(excl[y],x,kind)
      if gain>best:best=gain;arg=a,b,j,k
   if arg is None:return sum(scores),sum((sorted(q)for q in chunks),[])
   a,b,j,k=arg
   chunks[a][j],chunks[b][k]=chunks[b][k],chunks[a][j]
 normal=list(range(46));rng=random.Random(29041965)
 starts=[normal]+[rng.sample(normal,len(normal))for _ in range(5)]
 result=dict(shuffle=starts[1])
 for variant in ('calls','mask'):
  best,seq=min(optimize(q,variant)for q in starts)
  result[variant]=seq
  print(variant,best,seq,flush=True)
 return result
def evaluate(path,out=None):
 data=iter(by_row(path));i,first=next(data);assert i==1
 results=learn(first);dest=P(out or 'lanes/choices.json')
 if dest.exists():assert json.loads(dest.read_text())==results
 else:dest.write_text(json.dumps(results,indent=1)+'\n')
 layouts=dict(original=list(range(46)),**results)
 groups={k:[sum(1<<i for i in seq[s:s+16])for s in [0,16,32]]for k,seq in layouts.items()}
 rows=[]
 def check(i,raw):
  a=collections.Counter(events(raw))
  for name,packets in groups.items():
   stats=collections.defaultdict(collections.Counter)
   for (dc,ln,m),multiplicity in a.items():
    t=stats[dc,ln]
    t['events']+=multiplicity
    t['active']+=m.bit_count()*multiplicity
    for q in packets:
     if m&q:t['packets']+=multiplicity
     if m&q==q:t['full']+=multiplicity
   for (dc,ln),s in sorted(stats.items()):
    rows.append(dict(case=i,layout=name,phase='dc'if dc else 'tran',site='log'if ln else 'exp',**s))
 check(1,first)
 for i,raw in data:check(i,raw)
 with P('proof/lanes_counts.csv').open('w',newline='',encoding='utf8')as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 for fit in (True,False):
  for variant in groups:
   a=[q for q in rows if (q['case']==1)==fit and q['layout']==variant]
   v=sum(q['packets']for q in a)
   print('fit'if fit else 'remaining',variant,v,'active',sum(q['active']for q in a)/(16*v),flush=True)
if __name__=='__main__':evaluate(*sys.argv[1:])
