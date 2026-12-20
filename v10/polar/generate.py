"""Derive constants from one first-case diagnostic, ignoring voltages.
Generate homogeneous PMOS/NMOS implementations. In a mixed packet retain
the ordinary strict BSIM kernel. Distinct signs are tested at runtime."""
from pathlib import Path as P
import ast,math,re,json,struct,sys
def derive(b):
    n,p,k=struct.unpack_from('<3i',b)
    assert (n,p,k)==(46,48,238)
    slots=next(ast.literal_eval(x.value)for x in ast.parse(P('fieldlab/model.py').read_text()).body
            if isinstance(x,ast.Assign)and isinstance(x.targets[0],ast.Name)and x.targets[0].id=='slots')
    def val(i,j):return b[12+8*(k*i+j):20+8*(k*i+j)]
    def num(x):return struct.unpack('<d',x)[0]
    sign=[int(num(val(i,101)))for i in range(46)]
    assert sign==[-1]*24+[1]*22
    result={}
    for j in range(k):
        if j in slots:continue
        neg={val(i,j)for i in range(n)if sign[i]<0}
        pos={val(i,j)for i in range(n)if sign[i]>0}
        if len(neg)==len(pos)==1 and neg!=pos and all(math.isfinite(num(x))for x in neg|pos):
            result[str(j)]=[num(neg.pop()),num(pos.pop())]
    return result
def gen(folder):
    fixed=json.loads(P('polar/classes.json').read_text())
    uses=set()
    for a,b in [('dc','batchDC'),('batch','batch8')]:
        src=(folder/(a+'.ispc')).read_text()
        for i,label in enumerate(('neg','pos')):
            def rep(m):
                key=m[1]
                if key not in fixed:return m[0]
                uses.add(key)
                return '('+repr(fixed[key][i])+'d)'
            out=re.sub(r'\bF\(([0-9]+)\)',rep,src)
            out=out.replace('export void '+b+'(','export void '+label+b+'(')
            (folder/(a+label+'.ispc')).write_text(out)
    assert '101'in uses
    guard=['int pol=K[101*H2T]>0.;','int pol_ok=1;']
    for k in sorted(map(int,uses)):
        bits=[struct.unpack('<Q',struct.pack('<d',x))[0]for x in fixed[str(k)]]
        guard+=['{uint64_t tmp;memcpy(&tmp,K+%d*H2T,8); pol_ok &= (tmp==(pol?UINT64_C(%d):UINT64_C(%d)));}'%(k,bits[1],bits[0])]
    guard+=['if(!pol_ok)return 0;']
    with (folder/'guard.inc').open('a')as f:f.write('\n'+'\n'.join(guard)+'\n')
    print('specialized',len(uses),'constants per model')
if __name__=='__main__':
    if sys.argv[1]=='derive':
        value=derive(P(sys.argv[2]).read_bytes())
        with P(sys.argv[3]).open('x')as f:json.dump(value,f,indent=1);f.write('\n')
    else:gen(P(sys.argv[1]))
