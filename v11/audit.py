"""Audit all time samples and all requested voltages. No grading inside simulation."""
import argparse,hashlib,math,struct,json,csv,re
from pathlib import Path
from run import w,base,path,tech
from statistics import mean
def signals(raw):
    h,sep,b=raw.read_bytes().partition(b'Binary:\n')
    if not sep: raise ValueError('missing RAW payload')
    text=h.decode()
    cols=int(re.search(r'No. Variables:\s*(\d+)',text)[1])
    n=int(re.search(r'No. Points:\s*(\d+)',text)[1])
    names=tuple(t.split()[1] for t in text.split('Variables:\n')[-1].splitlines() if t.strip())
    if len(names)!=cols or names[0]!='time' or n*cols*8!=len(b) or n<2: raise ValueError('bad RAW shape')
    rows=list(struct.iter_unpack('<'+'d'*cols,b))
    if any(x[0]>=y[0] for x,y in zip(rows,rows[1:])): raise ValueError('bad time grid')
    if any(not math.isfinite(x)for row in rows for x in row):raise ValueError('nonfinite')
    return names,rows,hashlib.sha256(b).hexdigest()
def compare(a,b):
    names,ref,sha=a
    names2,sim,sha2=b
    if names!=names2 or any(abs(ref[k][0]-sim[k][0])>1e-20 for k in (0,-1)):raise ValueError('signals or interval mismatch')
    same=[t[0] for t in ref]==[t[0] for t in sim]
    z=dict(exact=int(sha==sha2),grid=int(same),points=len(sim),channels=len(names)-1,
           raw_sha=sha2,max_V=0,mae_V=0,worst_signal_mae_V=0,worst='',worst_time_s=0,over_1mV=0)
    if sha==sha2:return z
    best=0
    for first,second in ((ref,sim),(sim,ref)):
        errors=[0.]*(len(names)-1)
        j=0
        for row in first:
            while j+2<len(second) and second[j+1][0]<row[0]:j+=1
            l,r=second[j:j+2]
            f=max(0.,min(1.,(row[0]-l[0])/(r[0]-l[0])))
            for k in range(1,len(row)):
                estimate=l[k] if f==0 else r[k] if f==1 else l[k]+f*(r[k]-l[k])
                diff=abs(row[k]-estimate)
                errors[k-1]+=diff
                if diff>best:
                    best=diff;z.update(max_V=diff,worst=names[k],worst_time_s=row[0])
                if diff>1e-3:z['over_1mV']+=1
        z['mae_V']=max(z['mae_V'],mean(errors)/len(first))
        z['worst_signal_mae_V']=max(z['worst_signal_mae_V'],max(errors)/len(first))
    return z
def acct(folder):
    s=(folder/'log').read_text(errors='replace')
    if 'aborted' in s.lower() or 'fatal error' in s.lower():raise ValueError('aborted simulation')
    def field(key):
        m=re.search('(?m)^'+re.escape(key)+r' = ([\d\.eE+-]+)',s)
        return float(m[1]) if m else ''
    return {key:field(label)for key,label in zip(
        'eq nnz fill iters transient rejected load_s solve_s factor_s'.split(),
        ('Circuit Equations','Circuit original non-zeroes','Circuit fill-in non-zeroes','Total iterations',
         'Transient iterations','Rejected timepoints','Matrix load time','Matrix solve time','Matrix factor time'))}
def table(p,rows):
    with p.open('w',newline='') as f:
        cw=csv.DictWriter(f,list(dict.fromkeys(k for row in rows for k in row)))
        cw.writeheader();cw.writerows(rows)
def audit(refname,labels,dest):
    dest.mkdir(exist_ok=True,parents=True)
    cached={}
    allrows=[]; batches=[]
    for lab in labels:
        out=w/'runs'/lab
        j=json.loads((out/'run.json').read_text())
        batch=dict(label=lab,mode=j['args']['mode'],plan=j['args']['plan'],jobs=j['args']['jobs'],
                   limit=j['args'].get('batch'),wait_us=j['args'].get('wait'),wall=j['wall'],ready=j.get('ready',0),
                   tasks=len(j['results']),throughput=len(j['results'])/j['wall'])
        batch['compact']=int(j['args'].get('compact',False))
        ids=set(); rows=[]
        for r in j['results']:
            name=r['name']
            row=dict(label=lab,**r)
            f=out/name
            if r['rc']:raise ValueError((lab,name,r['rc']))
            if name not in cached:
                cached[name]=signals(w/'runs'/refname/name/'data.raw')
                orig=re.search('(?im)^\\.print\\s+tran\\s+(.+)',path(name).read_text())[1].lower().split()
                assert set(orig)==set(cached[name][0][1:]) and len(orig)==len(cached[name][0])-1
                assert abs(cached[name][1][-1][0]-1.e-9)<1.e-19
            row.update(acct(f))
            row['reorder_s']=float(re.search(r'(?m)^Matrix reorder time = ([\d\.eE+-]+)',(f/'log').read_text(errors='replace'))[1])
            row.update(compare(cached[name],signals(f/'data.raw')))
            if batch['mode']!='stock':
                m=[float(i)for i in (f/'metrics').read_text().split()]
                row.update(zip('active devices classes calls eval hits cross conflicts candidates wait_s gpu_rows'.split(),m))
                assert row['active'] and row['calls']>0
                ids.update(int(l.split()[0]) for l in (f/'classes').read_text().splitlines())
            rows.append(row)
        batch.update(classes=len(ids),max_V=max(r['max_V'] for r in rows),
                     mae_V=max(r['mae_V'] for r in rows),exact=sum(r['exact']for r in rows),
                     grid=sum(r['grid']for r in rows),max_queue=max(r['start']for r in rows),
                     mean_complete=mean(r['end'] for r in rows),job_wall_sum_s=sum(r['elapsed'] for r in rows))
        for k in ('devices','eval','hits','cross','conflicts','wait_s','gpu_rows'):
            batch[k]=sum(r.get(k,0)for r in rows)
        if batch['mode']=='gpu':
            with (out/'service.csv').open() as ff:service=next(csv.DictReader(ff))
            assert int(service['rows'])==batch['gpu_rows']==batch['eval']
            assert int(service['classes'])==batch['classes']
            batch['client_wait_s']=batch.pop('wait_s')
            batch.update(service)
        print(lab,'wall %.3f exact %d/%d peak %.5g MAE %.5g'%(batch['wall'],batch['exact'],len(rows),batch['max_V'],batch['mae_V']),flush=True)
        allrows+=rows;batches.append(batch)
    table(dest/'cases.csv',allrows);table(dest/'batches.csv',batches)
    table(dest/'inputs.csv',[dict(name=name,sha=hashlib.sha256(path(name).read_bytes()).hexdigest(),model_sha=hashlib.sha256(tech.read_bytes()).hexdigest(),cells=len(re.findall(rb'(?im)^x',path(name).read_bytes()))) for name in sorted(cached)])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path);p.add_argument('labels',nargs='+');p.add_argument('--ref',default='ref')
    a=p.parse_args();audit(a.ref,a.labels,a.out)
