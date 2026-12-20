"""Generate a broker only. The client ABI and MOS equations are unchanged."""
from pathlib import Path as P
import sys,json
w=P(sys.argv[1]);d=P(sys.argv[2])
assert json.loads((w/'active.json').read_text())==[0,1,4,5,46,47,48,49]+list(range(56,90))
s=(w/'broker.cu').read_text()
def swap(a,b):
 global s
 assert s.count(a)==1,(s.count(a),a);s=s.replace(a,b)
swap('struct Engine{',P('fleet/control.inc').read_text()+'\nstruct Engine{\n int trim=0;')
swap(' int used,pad,stage,b[2]', ' int same[MB_BATCH];\n int used,pad,stage,b[2]')
swap('__global__ void bring',P('fleet/wire.inc').read_text()+'\n__global__ void bring')
swap('unique_lock<mutex> guard(lock,try_to_lock);','LocalGuard guard(lock);')
swap('p.used++;','p.same[p.used]=!p.dirty[p.used]&&q->last==owner;p.used++;')
swap('gid=next++;','gid=cluster?cluster->next++:next++;')
swap('GPU(cudaSetDevice(id%cards));','GPU(cudaSetDevice(cluster?0:id%cards));')
swap('while(!finished.load(memory_order_relaxed)){','while(cluster?!__atomic_load_n(&cluster->end,__ATOMIC_ACQUIRE):!finished.load(memory_order_relaxed)){')
swap('            bring<<<','            if(trim)carry<<<p.used*32,128,0,stream>>>(p,mapped,dbuf);\n            else bring<<<')
swap('            commit<<<','            if(trim)compact_out<<<p.used*32,128,0,stream>>>(p,dbuf,mapped);\n            else commit<<<')
swap('cfg(i)->count,us[0],us[1],us[2],0.f','cfg(i)->count,us[0],us[1],us[2],(float)p.same[j]')
swap(' void run(char **argv){',P('fleet/fork.inc').read_text()+'\n void run(char **argv){')
swap('need(base!=MAP_FAILED,"mmap");close(fd);','''need(base!=MAP_FAILED,"mmap");close(fd);
    trim=opt("H2_CARRY",0);
    if(cards&&opt("H2_FLEET",0)){launch(8,argv);return;}''')
(d/'broker.cu').write_text(s)
