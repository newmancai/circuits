"""Compare numerical methods and placement together, including cold starts.
An execution always computes every DC root and every output from the input.
Prior solve data are read only by the offline validation stage, after timing.
"""
from stream import *
from accuracy_sweep import keypair
MATH={'strict':'strict','t2':'native2','x1':'vector1','x2':'vector2','c1':'checked1',
      'c2':'checked2','w2':'checkedwood2','state':'state2','wood':'wood2'}
RULES={'cpu':'cpu','fixed':'fixed','nap':'nap','flow':'flow','hybrid':'napflow',
       'backlog':'backlog','auto':'auto','pinned':'autofixed','wait':'napauto',
       'adaptive':'autoestimate','all':'all','home':'homelead',
       'offroot':'offroot','offflow':'offflow','offnap':'offnap'}
RULES.update({k:k for k in POLICIES if k.startswith(('tile','step','edge'))})
RULES.update({k:k for k in POLICIES if k.startswith(('ready','basewake','balancewake','dcwake','loadwake','alarm','engage','notify','throughput','pressure'))})
MATH.update(g2='guarded2',gc2='guardchecked2',g1='guarded1',m1='mesh1',m2='mesh2',mc2='meshchecked2',mc1='meshchecked1')
for idx in range(1,10):
    MATH['u'+str(idx)]='path'+str(idx)+'t2'
    MATH['uc'+str(idx)]='pathchecked'+str(idx)+'t2'
def setup(pattern,root):
    if pattern in ('one','four','many'):
        return [(0.,'publicsrc/task2')]*{'one':1,'four':4,'many':16}[pattern]
    if pattern not in ('sync','paced','surges'):raise ValueError(pattern)
    source=P(root)
    cfg=json.loads((source/'config.json').read_bytes())
    assert cfg['section']in ('D','E','F','G')
    result=[]
    for j,entry in enumerate(r for r in load(P('nextsp/tables/holdout_plan.csv'))if r['section']==cfg['section']):
        z=source/entry['table']/'table'
        t={'sync':0.,'paced':float(j)*93.,'surges':665.*(j//8)+[0.,0.,4.,17.,42.,113.,210.,453.][j%8]}[pattern]
        assert sha((z/'public100.sp').read_bytes())==entry['input_sha']
        result.append((t,str(z)))
    assert len(result)==16
    return result
def bench(tag,exe,out,n,life,pattern,root,arms,reps):
    q=P(out);q.mkdir()
    n=int(n);reps=int(reps)
    os.environ['NX_RECOVERY']='0';os.environ['NX_BOOT_FLOOR']='8'
    assert 1<=n<=8 and life in ('warm','cold')and 1<=reps<=20
    host=socket.gethostname()
    choices=arms.split(',')
    policies={}
    for m in choices:
        model,rule=m.split('-')
        policies[m]=(MATH[model],RULES[rule])
    jobs=setup(pattern,root)
    width=1 if len(jobs)==1 else 4
    os.environ['NX_SLOTS']=str(100*width)
    rng=random.Random(130429+sum(map(ord,host+pattern+life))+n)
    order=([choices]if life=='warm'else[])+[rng.sample(choices,len(choices))for _ in range(reps)]
    info=dict(host=host,controller=tag,client=sha(P(tag,'client').read_bytes()),resident=sha(P(exe,'resident').read_bytes()),
        script=sha(P('nextsp/stream.py').read_bytes()),cpus=sorted(os.sched_getaffinity(0)),cards=n,
        ids=os.environ['CUDA_VISIBLE_DEVICES'],lifecycle=life,pattern=pattern,replay=root,
        policies=policies,order=order,count=len(jobs),reps=reps,relays=int(os.getenv('NX_RELAYS','0')))
    assert len(info['cpus'])==16 and len(choices)==len(policies)
    (q/'config.json').write_text(json.dumps(info,indent=2))
    save(q/'inputs.csv',[dict(seq=i,arrival=t,src=r,input_sha=sha((P(r)/'public100.sp').read_bytes()))for i,(t,r)in enumerate(jobs)])
    sig={};runs=[];tables=[];bad=[]
    service=Service(str(P(exe)/'resident'),n,q/'service.log')if life=='warm'else None
    try:
        for rep,methods in enumerate(order,-int(life=='warm')):
            for key in methods:
                model,method=policies[key]
                if method!='cpu'and service is None:sp.run([sys.executable,'-B','nextsp/idle.py'],check=True)
                folder=q/('r%04d'%len(runs))
                stats,requests=submit(tag,exe,folder,n,width,jobs,method,service,model)
                assert not stats['error']and len(requests)==len(jobs)
                proof=[];allrows=[]
                for i,req in enumerate(requests):
                    where=folder/f'b{i:04d}'
                    counted=keypair(req['root'],where,bool(req['gpu_available']))
                    h=sha(''.join(r['sha']for r in counted).encode())
                    identity=(model,req['root'])
                    if h!=sig.setdefault(identity,h):
                        bad.append(dict(key=key,run=folder.name,table=i,signature=h,observed=sig[identity]))
                        save(q/'differences.csv',bad)
                    p=dict(key=key,rep=rep,run=folder.name,table=i,signature=h,
                           **{k:sum(r[k]for r in counted)for k in counted[0]if k not in ('idx','sha','eta','reject_codes')})
                    proof.append(p);tables.append(p)
                    assert p['points']==req['points']and p['retry']==req['retries']
                # A ready device may get zero work if the activity gate
                # retains every step on the host. Keep this case explicit.
                if not stats['device_batches']:assert sum(r['sent']for r in proof)==0
                seconds=stats['wall_ms']/1000.
                r=dict(rep=rep,key=key,folder=folder.name,math=model,**stats,
                       single_ms=requests[0]['full_ms']if len(jobs)==1 else '',
                       signature=sha(''.join(p['signature']for p in proof).encode()),
                       **{k:sum(p[k]for p in proof)for k in 'dc tran seeded corrected refused tested reevaluated gpu exec tr_gpu tr_sent sent accept rollback bytes timeout'.split()})
                r['arithmetic_reject']=sum(p['error']for p in proof)
                for k in 'same_row rotated meta_bytes less_in less_out reuse_y waitbridge donor abandoned ceiling attempts pauses repeated signals slow_wake relay_jobs relay_flips mesh_points promoted restrained stopped_mesh rejected_steps'.split():
                    r[k]=sum(p[k]for p in proof)
                for k in 'recorded consulted hints limited relaxed waitguide exhausted'.split():
                    r[k]=sum(p[k]for p in proof)
                runs.append(r)
                save(q/'runs.csv',runs);save(q/'proof.csv',tables)
                print('RUN',rep,key,round(seconds*1e3,2),round(stats['p99_ms'],2),r['gpu'],r['seeded'],stats['retries'],len(bad),flush=True)
    finally:
        if service:service.close()
    print('JOINT_OK',len(runs),'changed',len(bad),flush=True)
if __name__=='__main__':bench(*sys.argv[1:])
