import runpy,csv
from pathlib import Path as P
f=runpy.run_path('packet/code.py')['main']
for variant in 'QRT':
    n=16 if variant=='T'else 8
    names=['exactDC','exactTR']if n==16 else ['half_batchDC','half_batch8']
    folder=P('width'+variant+'_obj')
    path=folder/'code.csv'
    if not path.exists():f(path,[(n,folder,names)])
    result=list(csv.DictReader(path.open()))
    assert len(result)==2
    for v in result:
        z=int(v['zmm_sites']);y=int(v['ymm_sites'])
        print(variant,v['phase'],'zmm',z,'ymm',y)
        assert (z>0 if variant!='Q'else z==0)
