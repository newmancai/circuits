"""Keep binary, input, GPU, CPU set and thread count fixed; compare OpenMP binding."""
from pathlib import Path as P
import os,sys,subprocess as sp,socket,time,hashlib,json,random,csv
dest=P(sys.argv[1]);bench=P(sys.argv[2]);dest.mkdir(exist_ok=True)
for x in ['source','binaries']:sp.run(['sha256sum','-c',bench/(x+'.sha256')],stdout=sp.DEVNULL,check=True)
host=socket.gethostname().split('.')[0];gpu=os.environ['CUDA_VISIBLE_DEVICES']
def dig(f):return hashlib.sha256(f.read_bytes()).hexdigest()
manifest=dest/'manifest.jsonl'
past=set()
if manifest.exists():
    for r in map(json.loads,manifest.read_text().splitlines()):
        assert r['hash']==dig(P(r['log'])) and r['node']==host
        past.add(r['log'])
for c in list(csv.DictReader(open('inventory.csv',encoding='utf-8-sig')))[:5]:
    name=c['case']
    f=P(os.environ['MTX_DIR'],name+'.mtx')
    if not f.is_file():f=P('mtx',name+'.mtx')
    assert c['mtx_sha256']==dig(f)
    for rep in range(3):
        opts=['unbound','places','active','places_active']
        random.Random(str(rep)+host+name).shuffle(opts)
        for variant in opts:
            log=dest/(name+'--'+variant+'--'+str(rep)+'.log')
            if str(log) in past:continue
            assert not sp.check_output(['nvidia-smi','-i',gpu,'--query-compute-apps=pid','--format=csv,noheader']).strip(),'GPU busy'
            env=dict(os.environ,OMP_DYNAMIC='FALSE',OMP_NUM_THREADS='16',FRONT_THREADS='16')
            for k in ['OMP_PLACES','OMP_PROC_BIND','OMP_WAIT_POLICY']:env.pop(k,None)
            if 'places' in variant:env['OMP_PLACES']='cores'
            if 'active' in variant:env['OMP_WAIT_POLICY']='active'
            start=time.time()
            with log.open('wb') as dst:
                try:rc=sp.run(['taskset','-c','64-79',bench/'v10_open',f,'10','auto','0','8','7','static'],
                              env=env,stdout=dst,stderr=sp.STDOUT,timeout=90).returncode
                except sp.TimeoutExpired:rc=124
            r=dict(node=host,case=name,card=gpu,cores='64-79',rep=rep,variant=variant,rc=rc,hash=dig(log),log=str(log),start=start,wall=time.time()-start)
            with manifest.open('a') as m:m.write(json.dumps(r)+'\n')
            past.add(str(log));print(len(past),name,variant,rep,rc,round(r['wall'],3),flush=True)
print('FINISHED',len(past))
