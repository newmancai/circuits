"""Add an optional sleeping wait to a single ngspice client. The request
remains outstanding until either a real checked solution or a CPU retry."""
import sys
from pathlib import Path
d=Path(sys.argv[1])
p=d/'ngspice-47/src/maths/ni/niiter.c'
s=p.read_bytes().decode('latin1')
def edit(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
edit('#include <immintrin.h>',r'''#include <immintrin.h>
#include <errno.h>
#include <linux/futex.h>
#include <sys/syscall.h>
static int h2sleep;
static double h2startup;''')
edit('int n=(int)s->KLUmatrixN,nz=s->KLUmatrixAp[n];\n    if(!h2ctl){',r'''int n=(int)s->KLUmatrixN,nz=s->KLUmatrixAp[n];
    h2nr=n;h2nz=nz;
    if(!h2ctl){
        const char *marker=getenv("H2_READY");h2sleep=getenv("H2_SLEEP")!=NULL;
        double t0=h2now();
        if(marker)while(access(marker,F_OK)){
            if(h2now()-t0>30.e6)exit(91);
            struct timespec ts={0,50000};nanosleep(&ts,NULL);
        }
        h2startup=h2now()-t0;''')
edit('    __atomic_store_n(h2ctl,1,__ATOMIC_RELEASE);','    h2ctl[5]=h2sleep;\n    __atomic_store_n(h2ctl,1,__ATOMIC_RELEASE);')
edit('        _mm_pause();',r'''        if(h2sleep){
            struct timespec wait={30,0};
            long rc=syscall(SYS_futex,h2ctl,FUTEX_WAIT,1,&wait,NULL,0);
            if(rc<0&&errno!=EAGAIN&&errno!=EINTR)exit(92);
        }else _mm_pause();''')
edit(r'spins=%llu\n',r'spins=%llu init_wait_us=%.6f\n')
edit('h2rpcus,h2ticks);','h2rpcus,h2ticks,h2startup);')
p.write_bytes(s.encode('latin1'))
s=Path(sys.argv[2]+'/x2live.cu').read_text()
edit('#include <unistd.h>','#include <unistd.h>\n#include <sys/syscall.h>\n#include <linux/futex.h>')
edit('        __atomic_store_n(ctl,reject?3:2,__ATOMIC_RELEASE);',r'''        int notify=ctl[5];
        __atomic_store_n(ctl,reject?3:2,__ATOMIC_RELEASE);
        if(notify)syscall(SYS_futex,ctl,FUTEX_WAKE,1,nullptr,nullptr,0);''')
edit('    puts("READY");',r'''    {ofstream file(dir+"/online");need(bool(file),"start marker");}
    puts("READY");''')
(d/'service.cu').write_text(s)
