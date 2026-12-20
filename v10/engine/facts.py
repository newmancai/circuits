from pathlib import Path as P
import sys
v=P(sys.argv[1])
with (v/'prune.py').open('a')as f:f.write(r'''
upd('                if(!h2guard(K))',r"""                if(getenv("H2_FACTS")){
                    fprintf(stderr,"MOSFLAGS ");
                    for(int z=0;z<H2P;z++){
                        double x=K[z*H2T];char c=(x==0.? (signbit(x)?'z':'0'):x==1.?'1':x==-1.?'m':'x');
                        fputc(c,stderr);
                    }
                    fputc('\n',stderr);
                }
                if(!h2guard(K))""")
''')
