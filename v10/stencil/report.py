"""Device-level telemetry. No time of this instrumented run is a speed claim."""
import tarfile,sys,re,collections as cc,csv,json
from pathlib import Path as P
def collect(host):
    kinds=['tran','dc'];ph=[cc.Counter(),cc.Counter()];slot=cc.defaultdict(cc.Counter);writes={}
    with tarfile.open(f'{host}-stobs.tgz','r|gz')as z:
        for f in z:
            if f.name.endswith('_tran.out'):
                key=P(f.name).name;b=z.extractfile(f).read()
                assert writes.setdefault(key,b)==b
            if '--M/' not in f.name or not f.name.endswith('.log'):continue
            for line in z.extractfile(f).read().decode(errors='ignore').splitlines():
                if not line.startswith(('STENCIL ','POSITIONS ')):continue
                data={k:int(x) for k,x in (p.split('=')for p in line.split()[1:])}
                i=data.pop('phase')
                if line.startswith('STENCIL '):ph[i].update(data)
                else:slot[(i,data.pop('index'))].update(data)
    assert len(writes)==100 and len(slot)==84
    panels=[];entries=[]
    for i,x in enumerate(ph):
        assert x['devices']==[58393,80265][i]*46
        row=dict(phase=kinds[i],**x,frac_same=x['same']/x['devices'],active_D=x['drain']/x['devices'],active_S=x['source']/x['devices'])
        panels.append(row)
        for (m,k),v in sorted(slot.items()):
            if i==m:entries.append(dict(phase=kinds[i],index=k,devices=x['devices'],**v,frac_nonzero=v['nonzero']/x['devices'],toggle=v['changes']/x['devices']))
    return panels,entries
def main():
    panels,entries=collect('g0010')
    assert (panels,entries)==collect('g0011')
    for name,rows in [('stencil_coverage',panels),('stencil_slots',entries)]:
        with P(f'proof/{name}.csv').open('w',newline='')as f:
            w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
    for q in panels:
        print(q)
        print(' '.join('%d=%.2f/%.2f'%(t['index'],t['frac_nonzero'],t['toggle'])for t in entries if t['phase']==q['phase']and t['frac_nonzero']!=1))
if __name__=='__main__':main()
