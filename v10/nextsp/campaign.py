"""Cold lifecycle on disjoint derived requests in a single queue.

The input list is frozen before any simulation. Reference data from a completed
independent scan are consulted ONLY after each timed submission exits. Hashes
of all exported *text* records must match both the CPU and GPU scan. The
row-level reference statistics for the scan are reported separately.
"""
from stream import submit,POLICIES
from measure import *
from multibatch import percent
from expand import lib

choices={'cpu':('cpu',0),'dc2':('autodc',2),'fixed2':('autofixed',2),
         'backlog2':('backlog',2),'backbare2':('backbare',2),'napfixed2':('napauto',2),'napflow2':('autoestimate',2),
         'naphome2':('autohome',2),'napflow1':('autoestimate',1),'naphome1':('autohome',1),
         **{'flow'+str(i):('auto',i)for i in [1,2,4,8]}}
def prepare(scan,pattern):
    meta=json.loads((scan/'manifest.json').read_bytes())
    label={'novel/100/100':'confirm','novel/100/0':'novel','novel/56/200':'last'}[meta['sequence']]
    plan=load(P('nextsp/tables')/(label+'_plan.csv'))
    assert len(plan)==len(meta['inputs'])
    parent=P(meta.get('existing') or scan)
    assert parent.is_dir()
    # This is a scripted arrival perturbation to the generated table order.
    # No model outputs, convergence information or times influence arrival.
    t=0.;queue=[];info=[]
    for j,(kind,seed) in enumerate(meta['inputs']):
        key=kind+str(seed);dest=parent/key/'table'
        if pattern=='waves':
            t=1030.*(j//10)+[0.,33.,47.,62.,160.,285.,392.,635.,686.,800.][j%10]
        elif pattern=='surges':
            t=990.*(j//8)+[0.,0.,6.,22.,72.,120.,452.,810.][j%8]
        else:assert pattern=='sync'
        assert key==plan[j]['name']and (dest/lib).is_file()and (dest/'public100.sp').is_file()
        queue.append((t,str(dest)))
        info.append(dict(id=j,table=key,arrival_ms=t,sha=plan[j]['input_sha']))
    return queue,info
def verify(scan,info,location,requests):
    signatures=[];proof=[]
    controls=checked=exact=comparable=0;critical=[]
    methods=json.loads((scan/'manifest.json').read_bytes())['methods']
    assert len(methods)>=3 and any('_regrid-10_'in a for a in methods)
    fixtures=load(scan/'runs.csv')
    assert len(requests)==len(info) and 0<len(info)<=100
    for b,row in enumerate(requests):
        i=info[b];path=location/f'b{b:04d}'
        assert row['idx']==b and row['at_ms']==i['arrival_ms']and P(row['root']).parent.name==i['table']
        assert sha((P(row['root'])/'public100.sp').read_bytes())==i['sha']
        names=[path/f'test_{j:03d}_tran.out' for j in range(1,101)]
        signature=sha(''.join(sha(f.read_bytes()) for f in names).encode())
        controls0=[r for r in fixtures if r['name']==i['table']]
        assert set(x['arm']for x in controls0)==set(methods)
        assert len(controls0)>=3 and all(signature==r['signature']for r in controls0),i
        assert all(int(r['controls'])==int(r['verified'])for r in controls0)
        trial=controls0[0]
        exact+=int(trial['exact']);comparable+=int(trial['n'])
        controls+=int(trial['controls']);checked+=int(trial['verified'])
        e=load(path/'events.csv')
        assert all(j==int(x['idx'])and float(x['eta'])<=1.e-10 for j,x in enumerate(e,1))
        assert len(e)==100 and sum(int(x['points'])for x in e)==row['points']
        assert sum(int(x['retry'])for x in e)==row['retries']
        signatures.append(signature)
        proof.append(dict(**i,signature=signature,points=row['points'],retries=row['retries'],
                    exact=trial['exact'],comparable=trial['n'],verified=trial['verified'],controls=trial['controls']))
    save(location/'proof.csv',proof)
    return dict(checked_tables=len(signatures),signature=sha(''.join(signatures).encode()),
                exact=exact,comparable=comparable,controls=controls,verified=checked)
def benchmark(tag,exe,path,scan,reps='3',pattern='waves',modes='cpu,flow1,flow2,flow4,flow8,dc2,fixed2'):
    path=P(path);scan=P(scan);reps=int(reps)
    assert re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}',str(path))
    assert 1<=reps<=12 and len(os.sched_getaffinity(0))==16
    assert os.getenv('NX_RECOVERY')=='10'and int(os.getenv('NX_BOOT_FLOOR','8'))==8
    queue,inputs=prepare(scan,pattern)
    cards=os.environ['CUDA_VISIBLE_DEVICES'].split(',')
    arms=modes.split(',')
    assert len(set(arms))==len(arms)and max(choices[m][1]for m in arms)<=len(cards)
    host=socket.gethostname()
    path.mkdir(mode=0o700)
    save(path/'inputs.csv',inputs)
    schedule=random.Random(961792+sum(map(ord,host))+(0 if pattern=='waves'else 58965))
    order=[schedule.sample(arms,len(arms))for _ in range(reps)]
    (path/'config.json').write_text(json.dumps(dict(host=host,cores=sorted(os.sched_getaffinity(0)),
        device_order=cards,recovery=10,pattern=pattern,scan=str(scan),rounds=order,
        arms={m:[POLICIES[choices[m][0]],choices[m][1]]for m in arms},
        client=sha((P(tag)/'client').read_bytes()),resident=sha((P(exe)/'resident').read_bytes())),indent=2))
    rows=[]
    for rep,methods in enumerate(order):
        for method in methods:
            mode,n=choices[method]
            os.environ['CUDA_VISIBLE_DEVICES']=','.join(cards[:n])
            if n:sp.run([sys.executable,'-B','nextsp/idle.py'],check=True)
            where=path/f'm{len(rows):03d}'
            r,requests=submit(tag,exe,where,n,4,queue,mode)
            assert not r['error'] and bool(r['device_batches'])==bool(n)
            proof=verify(scan,inputs,where,requests)
            assert not rows or proof['signature']==rows[0]['signature']
            service=(where/'service.log').read_text()if n else ''
            stats=[dict(re.findall(r'(\w+)=(\d+)',line))for line in service.splitlines()if line.startswith('CARD ')]
            assert len(stats)==n and all(int(a['active'])==0 and int(a['committed'])>0 for a in stats)
            counts={key:sum(int(x[key])for x in stats)for key in ['submitted','committed','rejected','bytes']}
            result=dict(rep=rep,method=method,cards=n,path=where.name,**r,**proof,**counts)
            result['p99_queue_ms']=percent([x['queue_ms']for x in requests],99)
            rows.append(result);save(path/'runs.csv',rows)
            print('CHECKED',rep,method,round(r['wall_ms'],2),round(r['p99_ms'],2),r['retries'],proof['verified'],flush=True)
    print('CAMPAIGN_OK',len(rows))
if __name__=='__main__':benchmark(*sys.argv[1:])
