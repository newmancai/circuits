"""Time-integrated error and switching landmarks, using recorded voltages.
Piecewise-linear integration is exact between the knots of both scans.
The extra metrics do not alter the solver or replace the competition script.
"""
from summarize import *
import sys,contextlib
sys.path.insert(0,str(ROOT.parent/'sweep'))
sys.path.insert(0,str(ROOT.parent/'engine'))
import waves,finer,expand
def accuracy(ref,test):
    t,x,u=ref;q,y,v=test
    assert abs(t[-1]-q[-1])<1.e-14
    grid=[t[-1]*i/4096 for i in range(4097)]
    kn=sorted(set(t)|set(q))
    def compare(a,b):
        m=waves.stats(a,waves.interp(q,b,t))
        s=waves.stats(waves.interp(t,a,grid),waves.interp(q,b,grid))
        d=[r-h for r,h in zip(waves.interp(t,a,kn),waves.interp(q,b,kn))]
        peak=max(map(abs,d));area=0.
        for ta,tb,l,r in zip(kn,kn[1:],d,d[1:]):
            if l*r>=0:area+=(tb-ta)*(abs(l)+abs(r))
            else:area+=(tb-ta)*(l*l+r*r)/(abs(l)+abs(r))
        return m['mae'],s['mae'],area/(2.*kn[-1]),peak,min(m['corr'],s['corr'])
    out=compare(x,y);inp=compare(u,v)
    a,b,c,d=[max(i,j)*1000 for i,j in zip(out[:4],inp[:4])]
    corr=min(out[4],inp[4])
    return dict(ref_mV=a,uniform_mV=b,integral_mV=c,peak_mV=d,corr=corr,
                pass_two=int(max(a,b)<1 and corr>.9),pass_three=int(max(a,b,c)<1 and corr>.9))
def features(w):
    t,y,u=w
    up=[];down=[]
    for a,b,l,r in zip(t,t[1:],y,y[1:]):
        if (l<.9)!=(r<.9):
            (up if r>l else down).append((a+(b-a)*(.9-l)/(r-l))*1.e6)
    return dict(points=len(t),out_final=y[-1],inp_final=u[-1],
                residual_high=int(y[-1]>.9),min_V=min(y),max_V=max(y),
                rises=len(up),falls=len(down),first_rise_us=up[0]if up else '',
                first_fall_us=down[0]if down else '',last_rise_us=up[-1]if up else '',
                last_fall_us=down[-1]if down else '')
def subset(r,key):return {k:r[k] for k in key.split()}
def rows(n):
    with (OUT/(n+'.csv')).open(encoding='utf-8')as f:return list(csv.DictReader(f))
def key(r):return r['table'],int(r['idx'])
def run():
    assert __debug__ and sys.byteorder=='little'
    with contextlib.ExitStack()as stack:
        saved={}
        def data(s,path,h='g0010'):
            if (h,s)not in saved:saved[h,s]=stack.enter_context(read(h,s))
            return saved[h,s].extractfile(path).read()
        tag='fine6';h='g0011'
        cfg=json.loads(data(tag,tag+'/config.json',h))
        z=saved[h,tag]
        checks=records(z,tag+'/checks.csv')
        assert cfg['host']==h and len(checks)==114
        public=ROOT.parent/'publicsrc/task2'
        assert digest((public/expand.lib).read_bytes())==cfg['model']
        assert digest((ROOT/'tables/refine_plan.csv').read_bytes())==cfg['plan']
        expected={key(r):r for r in rows('long_cases') if r['series']in ('rDense','rConfirm','rLast')}
        attempts={key(r):r for r in rows('long_attempts')}
        template=expand.load(public)
        scores=[];landmarks=[];traces=[];finebykey=group(checks,'table','idx')
        assert len(finebykey)==len(expected)==55
        # Read raw arrays in tar order. Retain only wave data, never an
        # extracted path, and verify each deck against the released inputs.
        cache={}
        for rec in checks:
            name=tag+'/'+rec['case']+'/'
            b=data(tag,name+'run.raw',h)
            assert digest(b)==rec['binary']
            (t,y,u),sig=waves.wave(b)
            assert sig==rec['body']and len(t)==int(rec['points'])
            assert max(b-a for a,b in zip(t,t[1:]))<=float(rec['step'])*1.00001
            cache[rec['case']]=(t,y,u)
        for (table,idx),rs in finebykey.items():
            i=int(idx);k=(table,i);e=expected[k]
            scope=e['series'];prefix=dict(series=scope,table=table,idx=idx)
            extra,base={'rDense':('newAffected','rNovel'),'rConfirm':('confirmAffected','rConfirm'),
                        'rLast':('rateAffected','rLast')}[scope]
            name=scope+'/'+table+'/'
            origin=base+'/'+table+'/stock/'
            deck=data(extra,origin+'%03d.sp'%i)
            assert deck==finer.deck(rs[0],template)
            candidate=data(extra,name+'b00_1/test_%03d_tran.out'%i)
            assert digest(candidate)==e['candidate_sha']
            traces0={'R10':waves.text(candidate)}
            if e['stock_status']=='converged':
                if e['screen_5s']=='ok':stock=data(extra,origin+'test_%03d_tran.out'%i)
                else:
                    a=attempts[k];assert a['deck']==digest(deck)
                    job=a['experiment']
                    stock=data(job,job+'/'+table+'_'+idx+'/stock/wave.out',a['host'])
                traces0['stock']=waves.text(stock)
            for method in ('gear','trap'):
                traces0[method+'5']=waves.text(data(scope,name+'control%03d/'%i+method+'5/wave.out'))
            for r in rs:
                assert r['series']==scope and digest(deck)==r['sha256']
                b=finer.modify(deck,r['method'],r['step'])
                assert digest(b)==r['deck'] and b==data(tag,tag+'/'+r['case']+'/deck.sp',h)
                label=r['method']+('125'if r['step']=='1.25e-9'else '03125')
                traces0[label]=cache.pop(r['case'])
            assert len(rs)in (2,4) and all(x in traces0 for x in ('trap125','gear125'))
            for label,w in traces0.items():
                landmarks.append(dict(**prefix,method=label,**features(w)))
            for a,b in [('gear125','trap125'),('gear125','R10'),('trap125','R10'),
                        ('gear125','stock'),('trap125','stock'),('gear125','gear5'),('trap125','trap5'),
                        ('gear03125','trap03125'),('gear03125','R10'),('trap03125','R10'),
                        ('gear03125','stock'),('trap03125','stock'),('gear03125','gear125'),
                        ('trap03125','trap125')]:
                if b not in traces0 or a not in traces0:continue
                scores.append(dict(**prefix,ref=a,method=b,**accuracy(traces0[a],traces0[b])))
            if 'stock'in traces0:
                # Display data on a common grid. Numerical checks above use
                # every original sample, independent of this visualization.
                x=[5.e-5*i/2000 for i in range(2001)]
                q={label:waves.interp(w[0],w[1],x)for label,w in traces0.items()}
                q['input']=waves.interp(traces0['R10'][0],traces0['R10'][2],x)
                for j,t in enumerate(x):
                    traces.append(dict(**prefix,time_us=round(t*1.e6,6),**{l:round(v[j],9)for l,v in q.items()}))
        assert not cache
        write('fine_metrics',scores);write('fine_landmarks',landmarks);write('fine_curves',traces)
        summary=[]
        for scope,r in group(scores,'ref','method').items():
            summary.append(dict(ref=scope[0],method=scope[1],cases=len(r),passed=sum(x['pass_three']for x in r),
                         median_integral_mV=med(r,'integral_mV'),worst_integral_mV=maxv(r,'integral_mV'),
                         worst_two_mV=max(maxv(r,'ref_mV'),maxv(r,'uniform_mV')),
                         worst_peak_mV=maxv(r,'peak_mV'),min_corr=min(nums(r,'corr'))))
        write('fine_summary',summary)
def test():
    a=([0.,.2,1.],[-1.,-.6,1.],[1.,1.,1.])
    b=([0.,.7,1.],[0.,0.,0.],[1.,1.,1.])
    assert abs(accuracy(a,b)['integral_mV']-500.)<1.e-11
    assert accuracy(a,a)['integral_mV']==0 and abs(features(a)['first_rise_us']-950000)<1.e-6
if __name__=='__main__':
    test()
    if '--test'not in sys.argv:run()
