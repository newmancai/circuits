"""Same SoA address stride. Compile the math with 8 = one AVX-512 vector."""
from pathlib import Path as P
import sys
d=P(sys.argv[1])
with (d/'prune.py').open('a')as f:f.write(r'''
a="""        for(int i=0;i<h->padded;i+=H2T)
            (hh_strict?(dc?exactDC:exactTR):(dc?batchDC:batch8))(h,fixed+i*H2P,values+i*H2IN,stamps+i*H2OUT);"""
b="""        for(int i=0;i<h->padded;i+=H2T){
            if(hh_strict){
                for(int lane=0;lane<H2T;lane+=8)
                    (dc?exactDC:exactTR)(h,fixed+i*H2P+lane,values+i*H2IN+lane,stamps+i*H2OUT+lane);
            }else (dc?batchDC:batch8)(h,fixed+i*H2P,values+i*H2IN,stamps+i*H2OUT);
        }"""
upd(a,b)
''')
