"""Rebuild the group medians from the two nodes. Standard library only."""
from pathlib import Path
from statistics import median
from collections import defaultdict
import csv,io,re
d=Path(__file__).resolve().parent/'results'
def render(batches):
    """Return the same CSV for local regeneration and read-only CI checks."""
    groups=defaultdict(list)
    for r in batches:
        key=re.sub(r'^([qbsfm])\d+-',r'\1-',r['label'])
        assert float(r['max_V'])<.001 and r['grid']==r['tasks']
        if r['mode']!='gpu':assert r['exact']==r['tasks']
        for node in ('both',r['node']):groups[key,node].append(r)
    assert len(batches)==len(set((r['node'],r['label'])for r in batches))==130
    with io.StringIO(newline='') as f:
        t=csv.writer(f,lineterminator='\n')
        t.writerow('series node repeats tasks wall_s lo_s hi_s throughput mean_completion_s mixed_pct kernel_ms d2h_ms peak_V'.split())
        for (key,node),rows in sorted(groups.items()):
            def med(k):
                a=[float(r[k]) for r in rows if r.get(k,'')]
                return round(median(a),6) if a else ''
            a=[float(r['wall'])for r in rows]
            mix=[100*int(r['mixed_requests'])/int(r['requests']) for r in rows if r.get('requests')]
            t.writerow([key,node,len(rows),rows[0]['tasks'],med('wall'),round(min(a),6),round(max(a),6),med('throughput'),
                        med('mean_complete'),round(median(mix),4) if mix else '',med('kernel_ms'),med('d2h_ms'),max(float(x['max_V']) for x in rows)])
        return f.getvalue()
def main():
    with (d/'batches.csv').open() as f:
        batches=list(csv.DictReader(f))
    (d/'summary.csv').write_text(render(batches),encoding='utf-8',newline='')
    print('batches',len(batches),'circuits',sum(int(t['tasks'])for t in batches))
if __name__=='__main__':main()
