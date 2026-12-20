"""Compare all 100 waveforms per table to a matched, solo CPU execution.
As a separate, untimed pass, check which clients actually received a seed.
Archive a small reproducible witness for each divergence, including counters.
"""
from measure import *
import shutil
def audit(dst,*tags):
    dest=P(dst);dest.mkdir()
    plan={r['input_hash']:r['table']for r in load(P('runE/runs.csv'))}
    methods={'x2':'x2','c2':'seedc1t2','w2':'woodc1t2'}
    hist={};ref={};audit=[];bad=[];example=None
    for label in tags:
        d=P(label)
        tmap={r['seq']:plan[r['input_sha']]for r in load(d/'inputs.csv')}
        for p in load(d/'proof.csv'):
            t=tmap[p['table']];key=p['key'];m=methods[key.split('-')[0]]
            if (t,m)not in hist:
                ref[t,m]=load(P('runE')/t/m/'summary.csv')
                hist[t,m]=sha(''.join(r['sha'] for r in ref[t,m]).encode())
            base=d/p['run']/('b%04d'%int(p['table']))
            info=dict(label=label,run=p['run'],key=key,rep=p['rep'],table=t,
                 expected=hist[t,m],signature=p['signature'],seeded=int(p['seeded']))
            same=hist[t,m]==p['signature']
            rows=load(base/'summary.csv')
            assert len(rows)==100 and sha(''.join(r['sha']for r in rows).encode())==p['signature']
            missed=changed=nonmatch=0
            top=0;donor=0;worst=0;asked=0
            for a,b in zip(rows,ref[t,m]):
                assert a['idx']==b['idx']
                wait=0
                if not same or a['seeded']=='0':
                    i=int(a['idx'])
                    path=base/('test_%03d.log'%i)
                    txt=path.read_text(errors='replace')
                    match=re.search(r'^NXEXT source=(\d+) distance=\d+ requested=(\d+) seeded=(\d+).*?waitbridge=(\d+)',txt,re.M)
                    source,query,used,wait=map(int,match.groups())
                    assert used==int(a['seeded'])
                    if not query:donor=i
                    asked+=query
                    worst=max(worst,wait)
                    if a['seeded']!=b['seeded'] or a['sha']!=b['sha']:
                        bad.append(dict(**info,idx=i,source=source,got=used,expected_seed=b['seeded'],wait_ns=wait,
                               dc=a['dc'],dc_ref=b['dc'],tr=a['tran'],tr_ref=b['tran'],sha=a['sha'],ref=b['sha']))
                        if not example:
                            example=base
                            for directory in (base,P('runE')/t/m):
                                root=dest/directory
                                root.mkdir(parents=True,exist_ok=True)
                                for w in [i,source]:
                                    for suffix in ['.log','_tran.out']:
                                        f='test_%03d'%w+suffix
                                        shutil.copyfile(directory/f,root/f)
                                shutil.copyfile(directory/'summary.csv',root/'summary.csv')
                missed+=a['seeded']!=b['seeded']
                changed+=a['sha']!=b['sha']
                nonmatch+=(a['seeded']==b['seeded'])!=(a['sha']==b['sha'])
            assert same==(changed==0)
            audit.append(dict(**info,donor=donor,missed=missed,changed=changed,unexplained=nonmatch,max_wait_bad_table_ns=worst))
        group=[a for a in audit if a['label']==label]
        print(label,'n',len(group),'diff',sum(x['changed']>0 for x in group),
              'rows',sum(x['changed']for x in group),'unexplained',sum(x['unexplained']for x in group),flush=True)
    save(dest/'tables.csv',audit)
    if bad:save(dest/'bad.csv',bad)
    print('AUDITED',len(audit),len(bad))
if __name__=='__main__':audit(*sys.argv[1:])
