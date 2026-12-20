"""Regenerate the interpolated sweeps and compare SHA-256 across both nodes.
This checker is independent of engine/variation.py and operates entirely in
memory. All inputs are reconstructed from the released parameter rows."""
import sys,random,re,json
from summarize import read,write,ROOT,digest,HOSTS
sys.path.insert(0,str(ROOT.parent/'sweep'))
from expand import load,instantiate
import newrows
def main():
    a,ps,rows,z=load(ROOT.parent/'publicsrc/task2')
    def derive(mode,seed):
        gen=random.Random(seed);ids=list(range(len(rows)));gen.shuffle(ids)
        table=[]
        for i,j in zip(ids,ids[33:]+ids[:33]):
            beta=.05 if mode=='local'else .25+.5*gen.random()
            v=[]
            for p,x,y in zip(ps,rows[i],rows[j]):
                v.append(x if x==y or p.startswith('m_')else format((1.-beta)*float(x)+beta*float(y),'.12e'))
            table.append(v)
        body='\n'.join(' '.join(s) for s in [ps]+table)
        b=(a+'.data ps\n'+body+'\n.enddata\n'+z.lstrip('\n')).encode()
        return table,digest(b)
    def compare(meta):
        mode=meta['mode'];seed=int(meta['seed']);assert mode in ('local','mix')
        table,h=derive(mode,seed)
        assert h==meta['input_sha'] and len(set(map(tuple,table)))==meta['unique']
        return table,h
    seen=set();out=[];proofs=[];hashes={};prior=set()
    with read('g0010','affected')as raw:
        for series in ['rTest','rFront','rSafe','rBound','rFinal']:
            domain=set()
            with read('g0010',series)as r0,read('g0011',series)as r1:
                m=json.load(r0.extractfile(series+'/manifest.json'))
                assert json.load(r1.extractfile(series+'/manifest.json'))['inputs']==m['inputs']
                for kind,seed in m['inputs']:
                    ident=kind+str(seed);k=series+'/'+ident+'/input.json'
                    u,v=[json.load(src.extractfile(k))for src in [r0,r1]]
                    assert u['input_sha']==v['input_sha']and u['mode']==kind and u['seed']==seed
                    table,h=compare(u)
                    n=0
                    for i in u['unscored']:
                        orig=(m.get('existing')or series)+'/'+ident+'/stock/%03d.sp'%i
                        deck=raw.extractfile(orig).read()
                        before=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
                        assert deck==instantiate(before,ps,table[i-1],z)
                        n+=1
                    out.append(dict(series=series,name=ident,seed=seed,kind=kind,input_sha=h,unique=u['unique'],
                                    checks=n,inputs=100,new_table=int(h not in hashes)))
                    hashes[h]=series
                    canonical={tuple(map(float,line))for line in table}
                    domain.update(canonical)
                    if series in ('rSafe','rBound','rFinal'):seen.update(canonical)
                proofs.append(dict(series=series,requests=len(m['inputs'])*100,unique_rows=len(domain),
                    different_from_earlier=len(domain-prior),also_in_earlier=len(domain&prior)))
                prior.update(domain)
        with read('g0010','finalQueue')as z0,read('g0011','finalQueue')as z1:
            k='finalQueue/inputs.json'
            s0,s1=[json.load(f.extractfile(k))for f in [z0,z1]]
            assert len(s0)==len(s1)==12
            for x,y in zip(s0,s1):
                assert x['input_sha']==y['input_sha']and x['at_ms']==y['at_ms']
                table,h=compare(x)
                prior.update(tuple(map(float,line))for line in table)
                out.append(dict(series='finalQueue',name=x['mode']+str(x['seed']),seed=x['seed'],kind=x['mode'],
                     input_sha=h,unique=x['unique'],checks=0,inputs=100,new_table=int(h not in hashes)))
                hashes[h]='finalQueue'
    prior.update(tuple(map(float,line))for line in rows)
    template=a,ps,rows,z
    plan=[]
    for mode,seed in newrows.seeds(256,0):
        samples,pairs=newrows.generate(mode,seed,template)
        current={tuple(map(float,line))for line in samples}
        assert len(current)==100 and current.isdisjoint(prior)
        prior.update(current)
        plan.append(dict(name=mode+str(seed),seed=seed,mode=mode,unique=100,prior_matches=0,
                         input_sha=digest(newrows.deck(template,samples))))
    write('novel_plan',plan[:100])
    write('confirm_plan',plan[100:200])
    write('last_plan',plan[200:])
    import holdout
    locked=[]
    for section in ['D','E','H','F','G']:
        for name,_,parameters,m in holdout.entries(section):
            v={tuple(map(float,line))for line in parameters}
            overlap=len(v&prior)
            assert len(v)==100 and overlap==(55 if section=='H'else 0)
            prior.update(v)
            locked.append(dict(table=name,section=section,mode=m['mode'],seed=m['seed'],
                         input_sha=m['input_sha'],prior_matches=overlap))
    write('holdout_plan',locked)
    verified=0
    for series,scope in [('rNovel',plan[:100]),('rDense',plan[:100]),('rConfirm',plan[100:200]),
                         ('rRate',plan[100:200]),('rLast',plan[200:])]:
      for host in HOSTS:
        if not (ROOT/(host+'-'+series+'.tgz')).exists():continue
        with read(host,series)as src:
            for item in scope:
                meta=json.load(src.extractfile(series+'/'+item['name']+'/input.json'))
                assert all(item[k]==meta[k]for k in ('seed','mode','input_sha','unique'))
                # Also reconstruct from the saved identities and interpolation weights.
                matrix=[]
                for i,j,beta in meta['pairs']:
                    u,v=rows[i-1],rows[j-1]
                    matrix.append([l if p.startswith('m_')or l==r else '%.12e'%((1.-beta)*float(l)+beta*float(r))
                                   for p,l,r in zip(ps,u,v)])
                assert digest(newrows.deck(template,matrix))==item['input_sha']
                verified+=1
    print('row-disjoint input hashes checked on nodes',verified)
    write('inputs',out)
    write('input_overlap',proofs)
    print('24,000 requests, different numerical rows',len(seen),'unique tables overall',len(hashes))
if __name__=='__main__':main()
