"""Reference wrappers use the same measured path. No reference is passed to
the external solver CLI. CKTSO, cuDSS and CUTLASS are optional."""
from pathlib import Path as P
import os,sys,json
sys.path.insert(0,str(P('publicbench').resolve()))
import tables
mode=sys.argv[2]
d=P(sys.argv[1])
lu=os.environ.get('LU_DIR','thin3')
if lu not in ('branch5','thin3'):raise ValueError(lu)
src=P('publicbench/bench.py').read_text().replace('branch4/',lu+'/').replace('kernels0/test','kernels5/test')
def replace(a,b):
 global src
 assert src.count(a)==1,a
 src=src.replace(a,b)
replace("else 'PASS 'in logs","else any(l.startswith('PASS') for l in logs.splitlines())")
replace("  if mode=='cpu':",'''  if mode in ('ours','external','race','smoke','cpu','options','cli'):
   gpu_list=os.environ['CUDA_VISIBLE_DEVICES'].split(',')
   reps=int(os.getenv('REPEATS','3')) if mode!='smoke' else 1
   assert 1<=reps<=20
   if mode=='cpu':
    add('klu',0,reps)
    if Path('cpu').exists():
     for j in (1,4,8,16):
      for m in ('split','fused'):add('ck'+m+str(j),0,reps)
   if mode=='options':
    for tag,opts in [('u',dict(COMBINED_PHASE=1)),('p',dict(COMBINED_PHASE=1,STATIC_PIVOTS=1)),('ir',dict(ACC_METHOD='ir')),('general',dict(FAMILY='general')),('multi',dict(FAMILY='multi')),('nomatch',dict(NOMATCH=1)),('match',dict(ACC_METHOD='match'))]:
     add(tag,1,reps,CUDSS_GRAPH=1,**opts)
   for g in (1,2,4,8):
    if g>len(gpu_list)or(g>1 and mode=='smoke'):continue
    if mode in ('ours','race','smoke'):add('lu',g,reps)
    if mode in ('ours','race','smoke','cli'):add('cli',g,1)
    if mode in ('race','external') or (mode=='smoke' and Path('mg0/mg').exists()):
     if g==1:
      add('cu',1,reps);add('graph',1,reps,CUDSS_GRAPH=1)
      add('p',1,reps,COMBINED_PHASE=1,CUDSS_GRAPH=1,STATIC_PIVOTS=1)
     else:add('mg',g,reps)
  elif mode=='obsolete': ''')
replace("  elif k in ['graph','cu','mg']:", """  elif mode=='options' or k=='p':
   env.update(SEQUENCE='static',CUDSS_DETAILS='1')
   cmd=['fair/bin/options' if k in ('u','p')else 'xnetwork/family',mtx,'keep','default']
  elif k in ['graph','cu','mg']:""")
replace("random.Random(408+int(host[-1]))","random.Random(408+sum(map(ord,host)))")
replace("for i in range(5):add(f'op{i}',1,3,OPS=i)","for i in range(5):add(f'op{i}',1,int(os.getenv('REPEATS','3')),OPS=i)")
scope={'__file__':__file__,'__name__':'core'}
exec(compile(src,'portable9','exec'),scope)
scope['main']()
rows=[]
for x in map(json.loads,(d/'runs.jsonl').read_text().splitlines()):
 k=x['method'];kind='klu'if k=='klu'else 'cpu'if k.startswith('ck')else 'lu'if k in ('lu','cli')or k.startswith('op')else 'cu'
 path=d/x['name']
 assert x['sha']==scope['digest'](path)
 row=tables.perrun(path.read_text(errors='replace'),kind,x['rc']or x['verified']or 0,11 if kind in ('lu','klu')else 7,cli=k=='cli')
 rows.append(dict(case=x['case'],method=k,cards=x['cards'],kind=kind,host=scope['socket'].gethostname(),wall_s=x['wall'],file=x['name'],**row))
tables.csvout(d/'process.csv',rows)
summary=tables.digestg(rows,['case','method','cards'])
tables.csvout(d/'summary.csv',summary)
for x in summary:
 print(x['case'],x['method'],x['cards'],x['passed'],'/',x['procs'],'ms',x.get('io','-'))
assert rows and all(x['valid'] for x in rows if x['kind']=='lu')
print('AUDITED')
