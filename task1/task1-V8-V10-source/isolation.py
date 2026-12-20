"""Validate isolated CPU data, and isolate effects of the OpenMP launch environment."""
from extended import *
def read_isolated(stage):
    data=[]
    for n in nodes:
        bind=(stage=='bindcheck')
        with archive(n,stage) as z:
            assert 'FINISHED' in load(z,stage+'.out')
            script='challenge/'+('binding' if bind else 'isolated')+'.py'
            assert extract(z,script)==Path(script).read_bytes()
            for r in map(json.loads,load(z,stage+('/manifest.jsonl' if bind else '/index.jsonl')).splitlines()):
                assert r['node']==n
                raw=extract(z,r['log']);assert digest(raw)==r['hash']
                q=info(raw.decode('utf8','replace'))
                assert (r['rc']==0)==(q['status']=='pass')
                if not r['rc']:assert q['trials']==7
                if not bind:
                    r['method']='ck'+str(r['threads'])+('f' if r['mode']=='fused' else '')
                    assert r['affinity']=='0-'+str(r['threads']-1)
                    if r['mode']=='fused' and not r['rc']:
                        q.pop('rf');q.pop('tri')
                    q.pop('threads',None)
                data.append(dict(**r,**q))
    if bind:
        seen=Counter((r['node'],r['case'],r['variant'],r['rep']) for r in data)
        assert max(seen.values())==1 and set(seen)==set(product(nodes,cases[:5],('unbound','active','places','places_active'),range(3)))
        result=aggregate_rows(data,['case','variant'])
    else:
        seen=Counter((r['node'],r['case'],r['threads'],r['mode'],r['rep']) for r in data)
        required=set()
        for q in source+follow:
            t=[8,16,32,48]+([1,4] if int(q['n'])<20000 else [])
            required.update(product(nodes,[q['case']],t,['split','fused'],range(3 if q['case'] in targets else 1)))
        assert max(seen.values())==1 and set(seen)==required,list(set(seen)^required)[:3]
        result=aggregate_rows(data,['case','method','mode','threads'])
        # No overlap with any other experiment that used cores 0-47.
        for node in nodes:
            prev=0
            for job,manifest in [('verify60','records'),('rivals','manifest'),('mix','index')]:
                with archive(node,job) as logs:
                    runs=map(json.loads,load(logs,job+'/'+manifest+'.jsonl').splitlines())
                    prev=max(prev,max(r['start']+(r.get('wall') or r['elapsed']) for r in runs))
            cur=sorted([r for r in data if r['node']==node],key=lambda x:x['start'])
            assert cur[0]['start']>prev
            assert all(a['start']+a['wall']<=b['start'] for a,b in zip(cur,cur[1:]))
    save_var(stage+'_trials.csv',data)
    save_var(stage+'.csv',result)
    print(stage,len(data),Counter((r.get('mode','gpu'),r['valid']) for r in result))
    return result
if __name__=='__main__':
    read_isolated('bindcheck')
    if '--binding' not in sys.argv:read_isolated('isolated')
