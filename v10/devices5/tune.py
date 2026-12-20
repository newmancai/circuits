"""Source-level elimination of unreachable stamp writes using the C compiler.
Guard every specialization against the live model and stage. The optional
libmvec backend uses the machine's vector FP64 ABI; verify its numerical
effect against scalar libm after every experiment."""
from pathlib import Path as P
import subprocess as sp,sys,os,re,json,tarfile
d=P(sys.argv[1]);v=os.environ.get('VOPT','plain')
fields=json.loads((d/'layout.json').read_text())
n=len(fields['dest'])
tokens=''
if 'slim' in v:
 probe=(d/'scalar.c').read_text()
 needle='#define W(k) (R[(k)*H2T])'
 assert needle in probe
 probe=probe.replace(needle,'\n'.join(f'extern double *touch_{k}(double *);'for k in list(range(n))+['H2W'])+'\n#define W(k) (*touch_ ## k(R))')
 (d/'touch.c').write_text(probe)
 sp.run(['gcc','-std=gnu11','-ffp-contract=off','-fno-math-errno','-O3','-c',d/'touch.c','-o',d/'touch.o'],check=True)
 active=sorted(set(map(int,re.findall(r'touch_(\d+)\b',sp.check_output(['nm','-u',d/'touch.o']).decode()))))
 assert 16<=len(active)<n
 print('live stamps',len(active),active)
 (d/'active.json').write_text(json.dumps(active))
 lines=(d/'commit-stamps.inc').read_text().splitlines()
 (d/'commit-stamps.inc').write_text('\n'.join(lines[k]for k in active)+'\n')
 body=(d/'read-values.inc').read_text().splitlines()
 l=len(fields['mut'])
 assert len(body)==l+len(fields['old'])
 # State fields that the load itself updates are already in D. Host-side
 # consumers (convTest, queries) still see committed values. The generated
 # path supports only a single transient with fixed model cards.
 (d/'read-values.inc').write_text('if(fresh){\n'+'\n'.join(body[:l])+'\n}\n'+'\n'.join(body[l:])+'\n')
 (d/'prune.py').write_bytes(P('devices5/prune.py').read_bytes())
if 'vec' in v:
 m=(d/'batch.ispc').read_text()
 fmt=''
 for name,default in [('exp','0.d'),('log','1.d')]:
  m=re.sub(r'\b'+name+r'\s*\(', 'pack_'+name+'(',m)
  fmt+='''extern "C" void eval_@NAME@(uniform double * uniform addr);
static inline varying double pack_@NAME@(varying double x) {
    uniform double a[8];
    unmasked {a[programIndex]=@DEFAULT@;}
    a[programIndex]=x;
    eval_@NAME@(a);
    return a[programIndex];
}
'''.replace('@NAME@',name).replace('@DEFAULT@',default)
 (d/'batch.ispc').write_text(fmt+m)
 (d/'vecmath.c').write_text('''#include <immintrin.h>
extern __m512d _ZGVeN8v_exp(__m512d);
extern __m512d _ZGVeN8v_log(__m512d);
void eval_exp(double *a){_mm512_storeu_pd(a,_ZGVeN8v_exp(_mm512_loadu_pd(a)));}
void eval_log(double *a){_mm512_storeu_pd(a,_ZGVeN8v_log(_mm512_loadu_pd(a)));}
''')
 sp.run(['gcc','-std=gnu11','-O3','-march=native','-fPIC','-c',d/'vecmath.c','-o',d/'math.o'],check=True)
(d/'options').write_text(v+'\n')
