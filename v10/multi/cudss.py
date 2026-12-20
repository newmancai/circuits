import sys
from pathlib import Path
d=Path(sys.argv[1])
s=Path('transfer/family.cpp').read_text()
def replace(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
replace('OK(cudssCreate(&h));',r'''int cnt=getenv("MG_COUNT")?atoi(getenv("MG_COUNT")):0;
    int devs[8]={0,1,2,3,4,5,6,7};
    require(cnt>=0 && cnt<=8 && !(cnt&&graph),"MG config");
    printf("mode mg=%d graph=%d\n",cnt,int(graph));
    if(cnt){OK(cudssCreateMg(&h,cnt,devs));}else{OK(cudssCreate(&h));}''')
replace('OK(cudssConfigCreate(&cfg));',r'''OK(cudssConfigCreate(&cfg));
    if(cnt){
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_DEVICE_COUNT,&cnt,sizeof(int)));
        OK(cudssConfigSet(cfg,CUDSS_CONFIG_DEVICE_INDICES,devs,cnt*sizeof(int)));
    }
    ''')
# MG phases synchronous per cuDSS manual. Do not rely on a default stream
# wait before beginning an MG phase when reloading input buffers.
replace('        fused();\n        read();double io','        if(cnt)OK(cudaStreamSynchronize(stream));\n        fused();\n        read();double io')
(d/'mg.cpp').write_text(s)
