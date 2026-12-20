"""Summarize donor solves and complete exact-factor attempts from measured pairs."""
from pathlib import Path as P
import csv,io,tarfile,gzip,hashlib,json,statistics as st
def save(fn,r):
 with P('proof',fn+'.csv').open('w',encoding='utf8',newline='')as f:
  w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for x in r for k in x)))
  w.writeheader();w.writerows(r)
def main():
 rows=[];detail=[];archive=[]
 for h in ['g0010','g0011']:
  for tag in ('rmeasure','rcross','fcfirst','rtest'):
   fn=P(f'{h}-{tag}.tgz')
   archive.append(dict(tag=tag,host=h,sha256=hashlib.sha256(fn.read_bytes()).hexdigest(),bytes=fn.stat().st_size))
   with tarfile.open(fn)as z:
    if tag in ('rmeasure','rcross'):
     b=z.extractfile(tag+'/pairs.csv.gz').read()
     table=csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(b))))
     cols=[];nz=[];keys=set();sets=set();ex=orig=ir=same=0
     single=[0]*4;both=[0]*4
     for x in table:
      key=x['case'],x['frame']
      assert key not in keys
      keys.add(key);sets.add(x['case'])
      cols.append(int(x['columns']));nz.append(int(x['entries']))
      ex+=int(x['bitwise']);same+=int(x['same_time'])
      orig+=float(x['fresh'])<=5.e-13;ir+=int(x['ok_at'])>=0
      if tag=='rmeasure':
       for i in range(4):
        good=float(x['error'+str(i)])<=1.
        single[i]+=good;both[i]+=good and float(x['x'+str(i)])<=1.
     assert len(keys)==58164 and len(sets)==99
     y=dict(host=h,tag=tag,frames=len(keys),instances=len(sets),same_time=same,exact=ex,
      median_changed_columns=st.median(cols),median_changed_entries=st.median(nz),fresh_strict=orig,ir_strict=ir)
     if tag=='rmeasure':
      for i in range(4):y['scaled'+str(i)]=single[i];y['with_x'+str(i)]=both[i]
     rows.append(y)
    else:
     for f in z:
      if not f.name.endswith('/result.json'):continue
      d=json.load(z.extractfile(f))
      trial=f.name.split('/')[-2]
      rr=d['runs']
      y=dict(host=h,tag=tag,trial=trial,experiment=trial.split('--')[-1],n=len(rr),full_ms=d['full_ms'])
      for k in ['fc_sender','fc_written','fc_seen','fc_hit','fc_miss','fc_late','fc_unusable','solves','tried','hits','exact','eligible','accepted_pred','retried']:
       if any(k in x for x in rr):y[k]=sum(int(x.get(k,0))for x in rr)
      detail.append(y)
 save('reuse_solve',rows);save('reuse_attempts',detail);save('reuse_archives',archive)
 print(len(rows),'solver summaries',len(detail),'live attempts')
if __name__=='__main__':main()
