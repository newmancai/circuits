"""Prospective and deliberately challenging sweeps at fixed topology.
Group D and group E are independent parameter tests. Group H is deliberately
enriched in earlier long trajectories and must not be pooled with either D or E.
Only the H diagnostic reads the identities of the previously selected cases.
F preserves every observed device tuple and its exact marginal counts but
randomizes correlations between parameter groups at the same topology.
G is a new validation cohort for the selected trajectory controller.
All continuous parameters of a case share the same convex combination."""
from measure import *
import expand,newrows,shutil
def seeds(kind):
    assert kind in ('D','E','H','F','G')
    if kind=='G':
        return [('blend',s)for s in random.Random(7699535532).sample(range(20000000,30000000),16)]
    if kind=='F':
        return [('permute',s)for s in random.Random(763823573).sample(range(10000000,20000000),16)]
    prior={s for _,s in newrows.seeds(256,0)}
    r=random.Random(8209649591)
    pool=[]
    while len(pool)<33:
        v=r.randrange(1000000,10000000)
        if v not in prior and v not in pool:pool.append(v)
    subset=pool[:16]if kind=='D'else pool[16:32]if kind=='E'else pool[32:]
    return [('near'if j%2==0 else 'wide',v)for j,v in enumerate(subset)]
def permute(seed,template,seen):
    _,params,original,_=template
    rng=random.Random(seed);groups={}
    for k,p in enumerate(params):groups.setdefault(p.split('_',1)[-1],[]).append(k)
    n=len(original);rows=[list(r)for r in original];mapping={}
    for name,idx in groups.items():
        order=list(range(n));rng.shuffle(order)
        for i,j in enumerate(order):
            for k in idx:rows[i][k]=original[j][k]
        mapping[name]=[j+1 for j in order]
    counts={}
    def key(i):return tuple(map(float,rows[i]))
    for i in range(n):counts[key(i)]=counts.get(key(i),0)+1
    # Only resolve identity collisions, without inspecting any circuit response.
    for i in range(n):
        if counts[key(i)]==1 and key(i) not in seen:continue
        for _ in range(10000):
            name=rng.choice(list(groups));j=rng.randrange(n);idx=groups[name]
            if i==j or all(rows[i][k]==rows[j][k]for k in idx):continue
            u,v=key(i),key(j)
            for k in idx:rows[i][k],rows[j][k]=rows[j][k],rows[i][k]
            x,y=key(i),key(j)
            if x!=y and x not in seen and y not in seen and not(counts.get(x,0)or counts.get(y,0)):
                counts[u]-=1;counts[v]-=1;counts[x]=counts[y]=1
                a=mapping[name];a[i],a[j]=a[j],a[i]
                break
            for k in idx:rows[i][k],rows[j][k]=rows[j][k],rows[i][k]
        else:raise RuntimeError('permutation identity collisions')
    for name,idx in groups.items():
        def marginal(table):return sorted(tuple(r[k]for k in idx)for r in table)
        assert marginal(rows)==marginal(original)
        assert all(rows[i][k]==original[mapping[name][i]-1][k]for k in idx for i in range(n))
    assert n==100 and len({tuple(map(float,v))for v in rows})==n
    assert seen.isdisjoint(counts_key for counts_key in counts if counts[counts_key])
    seen.update(key(i)for i in range(n))
    return rows,mapping
def blend(seed,template):
    _,fields,original,_=template
    rng=random.Random(seed);order=list(range(100));rng.shuffle(order)
    table=[];mapping=[]
    for i in order:
        a=original[i]
        while True:
            j,k=rng.sample([u for u in order if u!=i],2)
            if any(not p.startswith('m_')and len({x,y,z})>1 for p,x,y,z in zip(fields,a,original[j],original[k])):break
        w=rng.uniform(.12,.66);v=w*rng.uniform(.2,.8);u=w-v
        row=[x if p.startswith('m_')or x==y==z else '%.12e'%((1-w)*float(x)+u*float(y)+v*float(z))
             for p,x,y,z in zip(fields,a,original[j],original[k])]
        table.append(row);mapping.append((i+1,j+1,k+1,w,u,v))
    return table,mapping
def entries(section):
    template=expand.load()
    seen={tuple(map(float,v))for v in template[2]}
    for j,(mode,seed)in enumerate(seeds(section)):
        if section=='F':rows,pairs=permute(seed,template,seen)
        elif section=='G':rows,pairs=blend(seed,template)
        else:rows,pairs=newrows.generate(mode,seed,template)
        if section=='H':
            plan=load(P('nextsp/tables/refine_plan.csv'))
            assert len(plan)==55
            for i,r in enumerate(plan):
                name=r['table']
                rows[i]=newrows.generate(name[:4],int(name[4:]),template)[0][int(r['idx'])-1]
                pairs[i]=[name,int(r['idx']),None]
            assert len(set(tuple(map(float,v))for v in rows))==100
        name=section+f'{j+1:02d}'
        yield name,template,rows,dict(table=name,mode=mode,seed=seed,pairs=pairs,
                input_sha=sha(newrows.deck(template,rows)))
def materialize(section,root):
    plan=load(P('nextsp/tables')/'holdout_plan.csv')
    for name,template,rows,metadata in entries(section):
        rec=next(r for r in plan if r['table']==name)
        assert rec['input_sha']==metadata['input_sha']
        folder=root/name;folder.mkdir()
        (folder/'input.json').write_text(json.dumps(metadata,indent=2))
        src=folder/'table';src.mkdir()
        for k in [8,16,100]:
            (src/f'public{k:02d}.sp').write_bytes(newrows.deck(template,rows[:k]))
        with (src/'sweep.csv').open('w',newline='')as f:
            x=csv.writer(f);x.writerow(['row_id','golden']+template[1])
            for i,v in enumerate(rows,1):x.writerow([i,f'golden/test_{i:03d}_tran.out']+v)
        shutil.copyfile(P('publicsrc/task2')/expand.lib,src/expand.lib)
        a,ps,values,z=expand.load(src)
        assert values==rows
        a=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
        baseline=folder/'stock';baseline.mkdir()
        shutil.copyfile(src/expand.lib,baseline/expand.lib)
        for i,row in enumerate(rows,1):
            (baseline/f'{i:03d}.sp').write_bytes(expand.instantiate(a,ps,row,z))
        yield name
def controls(path,section,source,workers=16):
    from rescue_lab import runone,flags,caps,ThreadPoolExecutor
    assert section in ('D','E','H','F','G')and source in ('gear5','trap5','both')
    dst=P(path);dst.mkdir()
    for k in (1,2):
        flags['lte'+str(k)]='trtol='+str(k)
        caps['lte'+str(k)]='1e-06'
    methods=(['gear5','trap5']if source=='both'else[source])+['lte1','lte2']
    config=dict(host=socket.gethostname(),cores=sorted(os.sched_getaffinity(0)),
            methods=methods,section=section,exe=sha(P('fork47/orig').read_bytes()))
    (dst/'config.json').write_text(json.dumps(config,indent=2))
    for name in materialize(section,dst):
        base=dst/name
        tasks=[]
        for i in range(1,101):
            fold=base/f'x{i:03d}';fold.mkdir()
            for m in methods:
                tasks.append(('-',fold,base/'stock'/f'{i:03d}.sp',m,30 if m.endswith('5')else 5))
        with ThreadPoolExecutor(max_workers=min(int(workers),len(config['cores'])))as ex:
            log=list(ex.map(runone,tasks))
        save(base/'controls.csv',log)
        counts={m:sum(1 for r in log if not r['status']and r['mode']==m)for m in methods}
        assert all(counts[m]==100 for m in methods if m.endswith('5')),(name,counts)
        print(name,counts,flush=True)
    print('ORIGINALS_OK',section,flush=True)
if __name__=='__main__':controls(*sys.argv[1:])
