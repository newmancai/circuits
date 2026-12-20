"""How do DC sharing, integration tolerance, and comparator choice interact?
Recheck the exported files, the independent reference decks and both signals.
The public checker is run by grade_public.py, its transcripts are included."""
from summarize import *
import re,contextlib
from finecheck import accuracy,waves,features
def get(z,n):return z.extractfile(n).read()
def score(r):
    i,methods,ref,tight,stock,gold=r
    key=f'test_{i:03d}_tran.out'
    default=waves.text(stock);cache={};matches={}
    refs=[waves.wave(b)[0]for b in ref]
    peers={0:default,1:waves.wave(tight[0])[0],2:waves.wave(tight[1])[0]}
    out=[]
    for arm,v,b in methods:
        level=int((re.search('_tight-(\\d+)',arm)or[None,0])[1])
        h=digest(b)
        assert h==v['sha']and digest(stock)==v['stock_sha']
        w=waves.text(b)
        if h not in cache:
            q=[accuracy(g,w)for g in refs]
            a=accuracy(waves.text(gold),w)
            m=accuracy(default,w)
            assert int(m['pass_two'])==int(v['stock_grid'])*int(v['stock_uniform'])
            assert int(a['pass_two'])==int(v['grid'])*int(v['uniform'])
            assert abs(1000*float(v['mae'])-a['ref_mV'])<1.e-8
            cache[h]=dict(original=m['pass_two'],archive=a['pass_two'],exact=int(b==stock),
                    default_mV=max(m['ref_mV'],m['uniform_mV']),archive_mV=max(a['ref_mV'],a['uniform_mV']),
                    fine_both=min(z['pass_two']for z in q),fine_full=min(z['pass_three']for z in q),
                    fine_ref_mV=max(z['ref_mV']for z in q),fine_uniform_mV=max(z['uniform_mV']for z in q),
                    fine_integral_mV=max(z['integral_mV']for z in q),fine_peak_mV=max(z['peak_mV']for z in q),
                    fine_corr=min(z['corr']for z in q))
        a=accuracy(peers[level],w)
        out.append(dict(arm=arm,row=i,tight=level,script=int(v['script']),peer=a['pass_two'],
                 peer_exact=int(len(w)==len(peers[level])and all(list(x)==list(y)for x,y in zip(w,peers[level]))),peer_mV=max(a['ref_mV'],a['uniform_mV']),
                 **cache[h]))
    return out
def main():
    times=[];detailed=[];summary=[];controls={};tf={};inputs={};baseline={};grades={}
    with contextlib.ExitStack()as stack:
        fine=stack.enter_context(read('g0010','publicFine'))
        ref=stack.enter_context(read('g0010','tight47'))
        grade=stack.enter_context(read('g0010','mathGrade'))
        public=ROOT.parent/'publicsrc/task2'
        for r in records(grade,'mathD/graded/index.csv'):
            assert r['script_sha']==digest((public/'scripts/verify_waveform.py').read_bytes())
            q=records(grade,'mathD/graded/'+r['first']+'/verification.csv')
            assert [int(k['row'])for k in q]==list(range(1,101))
            assert digest(''.join(i['sha']for i in q).encode())==r['signature']
            grades[r['signature']]=q
        for h in HOSTS:
            with read(h,'mathD')as z:
                info=json.loads(get(z,'mathD/input.json'))
                assert info['host']==h and info['cores']==list(range(32,48))
                assert info['hash']==digest((public/'public100.sp').read_bytes())
                # Read the wave files once in archive order.
                files={p.name:get(z,p.name)for p in z.getmembers()if p.name.endswith('_tran.out')}
                stock=[files[f'mathD/stock/test_{i:03d}_tran.out']for i in range(1,101)]
                for r in records(z,'mathD/runs.csv'):
                    name=r['arm'];path='mathD/'+r['batch']+'/'
                    a=[files[path+f'test_{i:03d}_tran.out']for i in range(1,101)]
                    assert digest(''.join(digest(b)for b in a).encode())==r['signature']
                    assert a==inputs.setdefault(name,a) and stock==baseline.setdefault('stock',stock)
                    q=grades[r['signature']]
                    assert len(q)==100 and float(r['eta'])<=1.e-10 and int(r['retries'])==0
                    c=records(z,path+'counters.csv')
                    for i in range(100):
                        assert q[i]['sha']==digest(a[i])
                    if int(r['trial'])>=0:
                        def total(k):return sum(int(float(t.get(k,'0')))for t in c)
                        times.append(dict(host=h,**r,seeded=total('seeded'),corrected=total('corrected'),
                             refused=total('refused'),rank=total('rank'),source_wait_ms=total('waitbridge')/1.e6))
                assert len(info['methods'])==len(inputs)
        grade_of={r['arm']:grades[r['signature']]for r in times}
        assert len(timing:=group(times,'arm'))==len(inputs)==11 and len(times)==66
        # Load and hash the unmodified simulator outputs. Only the integration
        # options and maximum step are allowed to differ between control decks.
        for src,prefix,kind,box in [(fine,'fidelity','fine',controls),(ref,'tight47','lte',tf)]:
            for r in records(src,prefix+'/controls.csv'):
                i=int(r['case'].removeprefix('sample'));k=r['mode']
                loc=prefix+f'/sample{i:03d}/'+k+'/'
                raw=get(src,loc+'run.raw')
                assert digest(waves.export(raw)[0])==r['sha']and int(r['status'])==0
                deck=get(src,loc+'deck.sp')
                if kind=='fine':
                    opts='method='+k[:-1]+(' maxord=2'if k=='gear5'else '')+' reltol=1e-5 trtol=1'
                    needle=('.options '+opts+'\n.tran 1e-09 5e-05 0 5e-09').encode()
                    assert needle in deck
                else:
                    needle=('.options trtol='+k[-1]+'\n.tran 1e-09 5e-05 0 1e-06').encode()
                    assert needle in deck
                    assert waves.export(raw)[0]==inputs['p0_noclone-1_tight-'+k[-1]][i-1]
                original=deck.replace(needle,b'.tran 1e-09 5e-05 0 1e-06')
                assert original==baseline.setdefault(i,original)
                box[i,k]=raw
    tasks=[]
    for i in range(1,101):
        methods=[(n,grade_of[n][i-1],inputrow[i-1])for n,inputrow in inputs.items()]
        tasks.append((i,methods,[controls[i,k]for k in ('gear5','trap5')],[tf[i,k]for k in ('lte1','lte2')],
               stock[i-1],(public/f'golden/test_{i:03d}_tran.out').read_bytes()))
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=min(4,os.cpu_count() or 1))as pool:
        for q in pool.map(score,tasks):detailed.extend(q)
    labels='script archive original exact peer peer_exact fine_both fine_full'.split()
    fields='dc tran full_ms outer_ms seeded corrected refused points retries'.split()
    for (arm,),v in timing.items():
        rows=[r for r in detailed if r['arm']==arm]
        assert len(v)==6 and len(rows)==100
        summary.append(dict(arm=arm,**{k:med(v,k)for k in fields},**{k:sum(r[k]for r in rows)for k in labels},
                    max_peer_mV=maxv(rows,'peer_mV'),median_integral_mV=med(rows,'fine_integral_mV'),
                    max_integral_mV=maxv(rows,'fine_integral_mV'),max_peak_mV=maxv(rows,'fine_peak_mV'),
                    min_corr=min(nums(rows,'fine_corr'))))
    effects=[]
    for k in ['','_tight-1','_tight-2']:
        for tag in ['_cross-2','_cross-4']:
            effects.append(paired(times,'p0_noclone-1'+tag+k,'p0_noclone-1'+k,'full_ms','trial','arm'))
    write('math_tolerance',summary);write('math_tolerance_rows',detailed);write('math_times',times);write('math_effects',effects)
if __name__=='__main__':main()
