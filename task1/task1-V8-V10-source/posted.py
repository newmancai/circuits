"""Independently verify column-level tests. Keep new and original cohorts distinct."""
from extended import *
def allrhs():
    result=[];ref=[];pairs=[]
    for n in nodes:
        with archive(n,'actual') as z:
            assert 'FINISHED' in load(z,'actual.out')
            for f in ['external/pair.sh','external/physical.py']:
                assert digest(Path(f).read_bytes())==digest(extract(z,f))
            for line in load(z,'actual/checks').splitlines():
                checksum,f=line.split()
                if f!='actual/gen':assert checksum==digest(extract(z,f))
            colspec=json.loads(load(z,'actual/pairs.json'))
            assert sum(r['cols'] for r in colspec)==198
            assert len(colspec)==14 and sum(1 for r in colspec if 'x_sha256' in r)==4
            for r in colspec:ref.append(dict(node=n,**r))
            seen=Counter()
            for s in load(z,'actual/records.jsonl').splitlines():
                q=json.loads(s);assert q['node']==n
                x=extract(z,q['log']);assert q['sha256']==digest(x)
                t=x.decode('utf8','replace')
                c=q['case'];m=q['method'];col=q['column']
                seen[c,q['phase'],m,col]+=1
                if m=='pairs':
                    if q['rc']==0:
                        ncol=int(kv(t)['count'])
                        temp=[kv(l) for l in t.splitlines() if l.startswith('pair ')]
                        assert len(temp)==ncol and [int(k['ix']) for k in temp]==list(range(ncol))
                        assert all(float(k['eta'])<=1.e-10 for k in temp)
                        pairs+= [dict(node=n,case=c,**k) for k in temp]
                    continue
                v=info(t)
                assert (q['rc']==0)==(v['status']=='pass')
                if not q['rc']:
                    assert 'rhs format=provided column='+str(col)+' ' in t and v['trials']==7
                    if m=='cu10g':assert v['graph']==1
                result.append(dict(**q,**v))
            need=set()
            for v in colspec:
                c=v['case']
                need.add((c,'reference','pairs',0))
                if v['cohort']=='followup' and v['reference_rc']==0:
                    need.update(product([c],['external'],['v10','cu10g','plus'],range(v['cols'])))
                if v.get('x_sha256'):need.update(product([c],['given'],['v10','cu10g','plus'],[0]))
            assert set(seen)==need and max(seen.values())==1
    for c in {x['case'] for x in ref}:
        a,b=[x for x in ref if x['case']==c]
        for k in ('case','cols','reference_rc','rhs_sha256','x_sha256','given_sha256'):
            assert a.get(k)==b.get(k)
    save_var('external_references.csv',ref)
    save_var('external_pairs.csv',pairs)
    save_var('external_trials.csv',result)
    new=aggregate_rows(result,['case','phase','column','method'])
    save_var('published_x.csv',[q for q in new if q['phase']=='given'])
    bycol=[dict(q,phase='initial',column=int(q['rep'])) for q in rows('verified_rhs.csv')]+[q for q in new if q['phase']=='external']
    for r in bycol:r.pop('rep',None)
    save_var('all_columns.csv',bycol)
    coverage=[]
    for phase in ['all','initial','external']:
        rows0=[r for r in bycol if phase=='all' or phase==r['phase']]
        assert len(rows0)%3==0
        for m,base in [('v10','cu10g'),('plus','cu10g'),('plus','v10')]:
            o={(x['case'],x['column'],x['method']):x for x in rows0}
            vals=defaultdict(list)
            for (name,i,method),r in o.items():
                if method==m and usable(r) and usable(o[name,i,base]):
                    vals[name].append(float(o[name,i,base]['io'])/float(r['io']))
            colvals=[t for v in vals.values() for t in v]
            # Restrict per-matrix statistics to matrices where every supplied column passed for both methods.
            equal={c:st.geometric_mean(v) for c,v in vals.items() if len(v)==sum(r['method']==m and r['case']==c for r in rows0)}
            row=dict(group=phase,method=m,against=base,columns=len(o)//3,matrices=len({r['case'] for r in rows0}),
                     passed=sum(usable(r) and r['method']==m for r in rows0),base_passed=sum(usable(r) and r['method']==base for r in rows0),
                     pairs=len(colvals),wins=sum(x>1 for x in colvals),geomean=st.geometric_mean(colvals),
                     equal_cases=len(equal),case_wins=sum(v>1 for v in equal.values()),case_geomean=st.geometric_mean(equal.values()))
            coverage.append(row)
            if m=='plus' and base=='cu10g':print(row)
    save_var('column_coverage.csv',coverage)
    save_var('column_failures.csv',[x for x in result if x['rc']] or [dict(status='no failures')])
    print('new jobs',len(result),'references',len(ref),'CPU failed',[x['case'] for x in ref if x['reference_rc']])
if __name__=='__main__':allrhs()
