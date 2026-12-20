"""Checks for stand-alone builds, application output and the fixed launcher."""
from backends import *
from app.route import host_rule
def verify():
    entries=[];posted=[];digests=set()
    for n in nodes:
        with archive(n,'shipment') as z:
            assert 'FINISHED 107 7' in load(z,'shipment.out')
            d='shipment/'
            libs=load(z,d+'libraries')
            assert not re.search('cktso|cudss|libglu|not found',libs,re.I)
            manifest=extract(z,d+'src.sha256')
            digests.add(digest(manifest))
            with tarfile.open(fileobj=io.BytesIO(extract(z,d+'src.tgz'))) as src:
                for line in manifest.decode().splitlines():
                    check,name=line.split()
                    assert check==digest(extract(src,name))==digest(Path(name).read_bytes()),name
            vals=json.loads(load(z,d+'test/given.json'))
            for rec in map(json.loads,load(z,d+'test/records.jsonl').splitlines()):
                assert rec['node']==n
                blob=extract(z,d+rec['log'])
                assert digest(blob)==rec['hash'],rec
                t=blob.decode('utf8','replace')
                assert 'backend='+rec['backend']+' mode=' in t
                if rec['mode']=='posted':
                    assert not rec['rc'] and 'SOLVED n=' in t
                    answer=extract(z,d+'test/'+rec['case']+'-'+rec['backend']+'.sol')
                    assert digest(answer)==rec['solution_sha']
                    v,=[v for v in vals if v['case']==rec['case'] and v['backend']==rec['backend']]
                    r,=[kv(l) for l in t.splitlines() if l.startswith('solution col=')]
                    assert v['relative']<=1.e-6 and float(r['eta'])<=1.e-10
                    posted.append({**rec,**v,**r})
                    continue
                r=host_result(t) if rec['backend']=='cpu' else info(t)
                if not rec['rc']:assert r['status']=='pass' and r['trials']==7
                else:assert r['status']!='pass'
                entries.append(dict(**rec,**r,sequence=rec['seq']))
    assert len(digests)==1
    have=Counter((r['node'],r['case'],r['backend'],r['sequence'],int(r['rep'])) for r in entries)
    required=set()
    for d in source+follow:
        c=d['case']
        path='cpu' if host_rule(int(d['n']),int(d['mtx_entries']),d['type']=='symmetric') else 'gpu'
        for n in nodes:
            for s in (['static','perturb','scaled'] if c in targets else ['static']):
                for i in range(3 if c in targets and s=='static' else 1):
                    required.add((n,c,path,s,i))
    assert max(have.values())==1 and set(have)==required
    reqpost={(n,'circuit_'+str(i),m) for n in nodes for i in range(1,5) for m in (['gpu','cpu'] if i<4 else ['gpu'])}
    assert len(posted)==14 and {(r['node'],r['case'],r['backend']) for r in posted}==reqpost
    table=combine_cpu(entries,['case','sequence','backend'])
    save_var('open_trials.csv',entries)
    save_var('open_policy.csv',table)
    save_var('open_published.csv',posted)
    save_var('open_failures.csv',[r for r in entries if r['rc']] or [dict(status='no failures')])
    print('Open source manifest',digests)
    print(Counter((r['sequence'],r['backend'],r['valid']) for r in table))
    for c in cases[:10]:
        x,=[r for r in table if r['case']==c and r['sequence']=='static']
        print(c,x['backend'],*[round(x.get(k,-1),4) for k in ('io','first','proxy','proxy_min','proxy_max','target','factor')])
if __name__=='__main__':verify()
