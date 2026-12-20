"""Check all per-table artifacts and join same-host, same-round comparisons."""
from summarize import *
import re
def main():
    raw=[];cards=[];details=[];effects=[]
    for tag,base,n in [('live100','rConfirm',100),('live100b','rConfirm',100),('liveA','rDense',100),('liveC','rLast',56)]:
        if not all((ROOT/f'{h}-{tag}.tgz').is_file()for h in HOSTS):continue
        expected=set()
        for h in HOSTS:
            with read(h,tag)as z,read(h,base)as reference:
                info=json.load(z.extractfile(tag+'/config.json'))
                assert info['host']==h and info['cores']==list(range(32,48))and info['recovery']==10
                layout=records(z,tag+'/inputs.csv')
                assert info['scan']==base
                bases=records(reference,base+'/runs.csv')
                assert len(bases)==3*n
                assert any('_regrid-10_' in r['arm'] for r in bases)
                sha_by_table={x['table']:json.load(reference.extractfile(base+'/'+x['table']+'/input.json'))['input_sha'] for x in layout}
                runs=records(z,tag+'/runs.csv')
                assert [(int(x['rep']),x['method'])for x in runs]==[(i,m)for i,L in enumerate(info['rounds'])for m in L]
                for v in runs:
                    loc=tag+'/'+v['path']+'/'
                    checks=records(z,loc+'proof.csv')
                    req=records(z,loc+'requests.csv')
                    assert len(checks)==len(req)==len(layout)==n==int(v['checked_tables'])
                    assert digest(''.join(r['signature']for r in checks).encode())==v['signature']
                    expected.add(v['signature'])
                    for x,y,p in zip(layout,req,checks):
                        assert x['table']==p['table']and float(x['arrival_ms'])==float(y['at_ms'])
                        assert x['sha']==p['sha']==sha_by_table[x['table']]
                        obs=[r for r in bases if r['name']==x['table']]
                        assert len(obs)==3 and all(p['signature']==r['signature']for r in obs)
                        assert float(y['eta'])<=1.e-10 and float(y['exit_ms'])<=float(v['wall_ms'])
                        assert y['points']==p['points']and y['retries']==p['retries']
                        details.append(dict(series=tag,host=h,method=v['method'],rep=v['rep'],table=x['table'],**y))
                    assert int(v['verified'])==int(v['controls'])==int(v['retries'])
                    assert sumv(req,'retries')==int(v['retries'])
                    gpu=int(v['cards'])
                    if gpu:
                        stats=[dict(re.findall(r'(\w+)=(\d+)',l))for l in z.extractfile(loc+'service.log').read().decode().splitlines()if l.startswith('CARD ')]
                        assert len(stats)==gpu and sumv(stats,'committed')==int(v['committed'])
                        cards.extend(dict(series=tag,host=h,method=v['method'],rep=v['rep'],**x)for x in stats)
                    raw.append(dict(series=tag,host=h,arrival=info['pattern'],**v))
        assert len(expected)==1
        q=[r for r in raw if r['series']==tag]
        choices=set(r['method']for r in q)
        for m in sorted(choices-{'cpu'}):
            for baseline in ['cpu','fixed2','dc2','flow1','flow2','napfixed2','backbare2']:
                if baseline==m or baseline not in choices:continue
                for metric in ['wall_ms','p99_ms']:
                    effects.append(dict(series=tag,**paired(q,m,baseline,metric,'rep','method')))
    assert raw
    keys='wall_ms started_ms stopped_ms device_batches cases_s queue_ms p99_queue_ms p50_ms p95_ms p99_ms max_response_ms retries submitted committed rejected bytes exact comparable verified'
    cols=['series','arrival','method','cards']
    write('campaign',grouped(raw,cols,keys))
    write('campaign_host',grouped(raw,cols+['host'],keys))
    write('campaign_trials',raw);write('campaign_cards',cards);write('campaign_requests',details)
    write('campaign_effects',effects)
if __name__=='__main__':main()
