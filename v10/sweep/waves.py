"""Strict double precision reader and two independent accuracy checks."""
from pathlib import Path
from array import array
import hashlib,math,re,sys,subprocess,functools
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'live'))
from compare import stats,interp
SIG=['v(v_out)','v(v_inp)']
def wave(data):
 h,o=re.split(rb'Binary:\r?\n',data,maxsplit=1)
 n=int(re.search(rb'No. Points:\s*(\d+)',h)[1])
 vars=[x.split()[1] for x in h.decode().split('\nVariables:\n')[1].splitlines() if x.strip()]
 if n<2 or len(o)!=n*24 or sorted(vars)!=sorted(['time']+SIG):raise ValueError((n,vars,len(o)))
 v=array('d');v.frombytes(o)
 if not all(map(math.isfinite,v)):raise ValueError('nonfinite wave')
 arr=[v[vars.index(k)::3]for k in ['time']+SIG]
 t=arr[0]
 if t[0]!=0 or not all(x<z for x,z in zip(t,t[1:])) or abs(t[-1]-5e-5)>1e-14:raise ValueError('incomplete or unordered time grid')
 return arr,hashlib.sha256(o).hexdigest()
def export(data):
 (t,a,b),sha=wave(data)
 s='Transient Analysis\n'+'-'*80+'\nIndex\ttime\t'+'\t'.join(SIG)+'\t\n'+'-'*80+'\n'
 s+=''.join('%d\t%.16e\t%.16e\t%.16e\t\n'%(i,x,y,z)for i,(x,y,z)in enumerate(zip(t,a,b)))
 return s.encode('ascii'),sha,len(t)
def text(b):
 lines=b.decode('utf8').splitlines()
 assert lines[2].split()==['Index','time']+SIG
 rows=[l.split()for l in lines[4:] if l.strip() and l.split()[0].isdigit()]
 assert all(int(r[0])==i and len(r)==4 for i,r in enumerate(rows))
 t,a,b=map(list,zip(*(map(float,r[1:])for r in rows)))
 assert all(math.isfinite(v) for x in [t,a,b]for v in x)
 assert t[0]==0 and abs(t[-1]-5e-5)<1e-14 and all(u<v for u,v in zip(t,t[1:]))
 return t,a,b
def metrics(gold,test):
 t,a,b=text(gold);q,x,y=text(test)
 grid=[t[-1]*i/4096 for i in range(4097)]
 def single(y,z):
  f=stats(y,interp(q,z,t));u=stats(interp(t,y,grid),interp(q,z,grid))
  return dict(f,uniform_mae=u['mae'],uniform_corr=u['corr'])
 d=[single(a,x),single(b,y)]
 return dict(golden_points=len(t),points=len(q),signals=d,mae=max(l['mae']for l in d),peak=max(l['peak']for l in d),corr=min(l['corr']for l in d),uniform_mae=max(l['uniform_mae']for l in d),uniform_corr=min(l['uniform_corr']for l in d))
def verify(i,p,root=Path('publicsrc/task2')):
 g=root/f'golden/test_{i:03d}_tran.out'
 d=metrics(g.read_bytes(),p.read_bytes())
 c=subprocess.run([sys.executable,'-B',str(root/'scripts/verify_waveform.py'),str(g),str(p),'--signals']+SIG,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 assert c.returncode in (0,1) and '2 signal(s):'in c.stdout,c.stdout
 return dict(d,accuracy=d['mae']<1e-3 and d['corr']>0.9,official=c.returncode==0,log=c.stdout)
