"""Post-hoc audit of GPU service and client counters.
Never uses H2STATS, which is the earlier backend, or updates a timed result.
Includes any discarded, failed attempts when auditing complete service totals.
"""
from measure import *
import collections
KEYS='sent accept gpu exec rollback error timeout bytes tr_gpu tr_sent proof'.split()
def count_all(base):
    result=collections.Counter()
    ndiscard=0
    for p in base.glob('test_*.log'):
        discarded=('.failed.'in p.name)
        text=p.read_bytes().decode(errors='replace')
        for l in text.splitlines():
            if l.startswith('HYBRID ')or l.startswith('NXEXT tr_sent='):
                v={k:int(x)for k,x in re.findall(r'\b(\w+)=(\d+)\b',l)if k in KEYS}
                if discarded and 'sent'in v:ndiscard+=v['sent']
                result.update(v)
    assert result['tr_gpu']<=result['gpu']<=result['exec']
    assert result['sent']==result['accept']+result['rollback']
    return {**{k:result[k]for k in KEYS},'wasted_sent':ndiscard}
def srv(p):
    values=collections.Counter()
    text=p.read_text()
    for line in text.splitlines():
        if line.startswith('CARD '):
            data={k:int(v)for k,v in re.findall(r'\b(\w+)=(\d+)\b',line)}
            assert data['active']==0
            values.update(data)
    assert values['submitted']>0
    return values
def run(root,dst):
    d=P(root);rows=load(d/'runs.csv')
    joint='folder'in rows[0]
    cfg=json.loads((d/'config.json').read_bytes())
    allq=[];services={}
    def add(k,start,where,name='main',included=1):
        v=count_all(where)
        allq.append(dict(run=k,idx=start,service=name,complete=included,**v))
    if (d/'service.log').is_file():services['main']=srv(d/'service.log')
    if joint:
        for r in rows:
            k=r['folder'];top=d/k
            if (top/'service.log').is_file():services[k]=srv(top/'service.log')
            for req in load(top/'requests.csv'):
                i=int(req['idx']);b=top/f'b{i:04d}'
                add(k,i,b,k if k in services else 'main')
    else:
        for r in rows:
            add(r['table'],r['method'],d/r['table']/r['method'])
        if (d/'failures.csv').is_file():
            for r in load(d/'failures.csv'):
                path=d/r['table']/r['method']
                assert path.is_dir()
                add(r['table'],r['method'],path,included=0)
    save(dst/(root+'.csv'),allq)
    proof=[]
    for name,card in services.items():
        q=[v for v in allq if v['service']==name]
        def total(k):return sum(r[k]for r in q)
        pair=dict(job=root,service=name,from_card=card['submitted'],from_client=total('sent'),
                committed=card['committed'],gpu=total('gpu'),rejected=card['rejected'],
                rollback=total('rollback'),device_bytes=card['bytes'],client_bytes=total('bytes'),
                timeouts=total('timeout'),discarded=total('wasted_sent'),verified=total('proof'))
        proof.append(pair)
        assert pair['from_card']==pair['from_client'] and pair['committed']==pair['gpu'] and pair['rejected']==pair['rollback'],pair
    if proof:save(dst/(root+'.checks.csv'),proof)
    print('CHECKED',root,len(allq),sum(r['gpu']for r in allq),len(proof),flush=True)
if __name__=='__main__':
    dst=P(sys.argv[1]);dst.mkdir()
    for k in sys.argv[2:]:run(k,dst)
