"""Build a standalone HTML viewer. Only embeds aggregated statistics,
original event times and a small set of the recorded electrical signals."""
from summarize import ROOT,OUT,read,write,records
from grids import trace
import csv,json,sys,math,collections
def table(name,keys,series=None):
    with (OUT/(name+'.csv')).open(encoding='utf8')as f:
        return [{k:r[k] for k in keys.split()}for r in csv.DictReader(f) if not series or r['series']in series]
def load():
    selected=['finalQueue','coldBurst','coldBurst2','cold4','oneBoot','coldSix','cold8','coldOne12','coldFinal','coldOne16','cold16']
    data={
        'public':table('public','series host variant full_ms outer_ms replicates',['prR','real']),
        'multi':table('multi_host','visible policy host wave_ms p99_dispatch throughput replicates',['finalMulti']),
        'campaign':table('campaign_host','host method wall_ms p99_ms cases_s queue_ms started_ms stopped_ms device_batches',['live100']),
        'stream':table('streams_host','series host mode wall_ms p99_ms queue_ms cases_s started_ms stopped_ms replicates',selected),
        'timeline':table('requests','series host mode rep idx at_ms start_ms exit_ms bank gpu_available',['coldBurst','coldBurst2','finalQueue']),
        'tail':table('long_summary','series requests stock_converged stock_aborted stock_unresolved stock_exact stock_both recovered checked verified worst_mV'),
        'math':table('experiments','experiment arm dc tran full_ms exact both'),
        'volts':[],
    }
    with read('g0011','pathM')as z:
        data['progress']=[{k:r[k] for k in ['seed','idx','horizon','alarm_work','work','total','progress_ns','failures']}
            for r in records(z,'pathM/segments.csv')if int(r['horizon'])<=4096]
    public=ROOT.parent/'publicsrc/task2'
    with read('g0010','prR')as z, (ROOT/'checks/g0010/prR/cuda/verification.csv').open(encoding='utf8')as f:
        for i,r in enumerate(csv.DictReader(f),1):
            fn=f'test_{i:03d}_tran.out'
            a=(public/'golden'/fn).read_bytes()
            b=z.extractfile('prR/b000/'+fn).read()
            assert b==z.extractfile('prR/b003/'+fn).read()and int(r['row'])==i
            data['volts'].append(dict(archive=trace(a),stock=trace(b),
                mae=float(r['mae'])*1e3,uniform=float(r['uniform_mae'])*1e3,peak=float(r['peak'])*1e3))
    assert len(data['volts'])==100
    curves=collections.defaultdict(list)
    labels='time_us input stock R10 gear125 trap125'.split()
    for row in table('fine_curves','table idx '+' '.join(labels)):
        ident=row['table']+' #'+row['idx']
        curves[ident].append([float(row[k])for k in labels])
    cost={}
    for r in table('fine_metrics','table idx method ref integral_mV peak_mV'):
        if r['method']in ('stock','R10')and r['ref']=='gear125':
            ident=r['table']+' #'+r['idx']
            cost[ident,r['method']]=float(r['integral_mV'])
    data['badcases']=[dict(id=k,raw=cost[k,'stock'],refined=cost[k,'R10'],trace=v)for k,v in curves.items()]
    data['badcases'].sort(key=lambda r:-r['raw'])
    assert data['badcases'] and all(len(i['trace'])==2001 for i in data['badcases'])
    data['policy']=table('campaign','series method replicates wall_ms p99_ms queue_ms cases_s',['live100b','liveA','liveC'])
    return data
def main():
    d=json.dumps(load(),ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    html=(ROOT/'viewer.html').read_text(encoding='utf8').replace('__INPUT_DATA__',d)
    assert '__INPUT_DATA__'not in html
    if OUT.parent!=ROOT:
        html=html.replace('href="REPORT.md"','href="../REPORT.md"').replace('href="RUN.md"','href="../RUN.md"')
    out=OUT.parent/'dashboard.html'
    out.write_bytes(html.encode('utf-8'))
    print(out.name,out.stat().st_size)
if __name__=='__main__':main()
