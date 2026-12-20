"""Clinical cases of the transient controller, independent standalone
NGSPICE processes. Performance here is only for diagnosis. Always benchmark
successful candidates again through a whole batch of 100 fresh jobs."""
from measure import *
from concurrent.futures import ThreadPoolExecutor
import shutil
from expand import lib
flags={
'stock':'','orig':'',
'gear4':'method=gear maxord=2 reltol=1e-4 trtol=2',
'gear5':'method=gear maxord=2 reltol=1e-5 trtol=1',
'trap4':'method=trap reltol=1e-4 trtol=2',
'trap5':'method=trap reltol=1e-5 trtol=1',
}
plans=['p0_mend-'+str(i) for i in [1,2,3,4,5,6,8,9,10,16,17]]
steps=[400,200,100,50,25,10]
methods={'s':'','trap':'method=trap reltol=1e-4','gear':'method=gear maxord=2 reltol=1e-4',
         'refine':'method=trap reltol=1e-5 trtol=1','lte':'trtol=1'}
caps={k+str(n):str(n)+'e-9'for k in methods for n in steps}
flags.update({k+str(n):v for k,v in methods.items()for n in steps})
def runone(args):
    tag,folder,file,policy,seconds=args
    d=folder/policy;d.mkdir()
    libpath=file.parent/lib
    shutil.copyfile(libpath,d/lib)
    u=file.read_text()
    assert u.count('.tran ')==1 and u.count(".save ")==1
    opts=flags.get(policy,'')
    if opts or policy in caps:
        assert '.tran 1e-09 5e-05 0 1e-06'in u
        u=u.replace('.tran 1e-09 5e-05 0 1e-06',('.options '+opts+'\n'if opts else '')+'.tran 1e-09 5e-05 0 '+caps.get(policy,'5e-09'))
    (d/'deck.sp').write_text(u)
    use_native=policy in flags and policy!='orig'
    exe=P('fork47/orig') if use_native else P(tag)/'client'
    e=options('p0' if policy in flags else policy)
    if not use_native:e['NS_LOGSTEP']='1'
    status=err='';t=time.monotonic()
    try:
        with (d/'run.log').open('wb')as f:
            p=sp.run([str(exe.resolve()),'-n','-b','-r','run.raw','deck.sp'],cwd=d,env=e,
                      stdout=f,stderr=sp.STDOUT,timeout=seconds)
        status=p.returncode
    except sp.TimeoutExpired:status=124
    wall=time.monotonic()-t
    q=(d/'run.log').read_text(errors='replace')
    def number(k):
        s=re.search('^'+k+r' = (\d+)',q,re.M);return int(s[1])if s else -1
    rec=dict(case=folder.name,mode=policy,status=status,work=number('Transient iterations'),
             attempts=count(q,'trials'),active=count(q,'actions'),trigger=count(q,'first_step'),
             rejects=count(q,'failed_newton'),maxit=count(q,'longest'),mix=count(q,'mixed'),be=count(q,'be'),
             minstep='',epoch='',wall_ms=wall*1e3,points=0,sha='',exact='',t_mae='',u_mae='',peak='',u_corr='')
    for k in ['trap5','gear5','gear4','trap4']:
        for col in ['ref_mae','u_mae','u_corr','peak']:rec[k+'_'+col]=''
    m=re.search(r'first_time=([\d.e+-]+) min_step=([\d.e+-]+)',q)
    if m:rec.update(epoch=float(m[1]),minstep=float(m[2]))
    if not status:
        try:
            b,s,n=waves.export((d/'run.raw').read_bytes())
            (d/'wave.out').write_bytes(b)
            rec.update(points=n,sha=sha(b))
        except (ValueError,AssertionError)as error:
            rec['status']=125
            (d/'invalid.txt').write_text(str(error))
    return rec
def main(tag,dst,files,tests='all',workers='8',limit='9'):
    top=P(dst);top.mkdir()
    with ThreadPoolExecutor(max_workers=int(workers))as pool:
        jobs=[]
        for col in files.split(','):
            k,path=col.split('=',1);folder=top/k;folder.mkdir()
            refs=[k for k in flags if k not in caps]
            modes=refs+plans if tests=='all'else refs+list(caps)if tests=='limits'else tests.split(',')
            for policy in modes:
                jobs.append((tag,folder,P(path),policy,float(limit)))
        rows=list(pool.map(runone,jobs))
    for row in rows:
        d=top/row['case']
        if row['status']==0:
            y=(d/row['mode']/'wave.out').read_bytes()
            for ref in ['stock','gear5','trap5','gear4','trap4']:
                path=d/ref/'wave.out'
                if not path.exists():continue
                b=path.read_bytes()
                r=waves.metrics(b,y)
                if ref=='stock':
                    row.update(exact=int(y==b),t_mae=r['mae'],u_mae=r['uniform_mae'],peak=r['peak'],u_corr=r['uniform_corr'])
                else:
                    row[ref+'_ref_mae']=r['mae'];row[ref+'_u_mae']=r['uniform_mae'];row[ref+'_u_corr']=r['uniform_corr'];row[ref+'_peak']=r['peak']
        value=lambda v:'%.4g'%v if v!='' else '-'
        print(row['case'],row['mode'],row['status'],row['work'],row['trigger'],row['points'],value(row['t_mae']),value(row['u_mae']),value(row['gear5_u_mae']),flush=True)
    save(top/'trials.csv',rows)
if __name__=='__main__':main(*sys.argv[1:])
