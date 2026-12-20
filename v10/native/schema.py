"""Generate only guarded topology and bound field names. No sweep rows or solutions."""
from pathlib import Path as P
import sys,re,runpy,struct,json,hashlib
spec=runpy.run_path('planlab/simulate.py')
import plan,expand
def sha(t):return hashlib.sha256(t).hexdigest()
def main(dest):
    folder=P('publicsrc/task2')
    inp=(folder/'public100.sp').read_bytes()
    a,params,rows,z=expand.read_table(inp)
    assert len(rows)==100 and len(params)==92
    text=inp.decode().replace('\r\n','\n')
    assert text.count('.data ps\n')==text.count('.enddata\n')==1
    c=text.index('.data ps\n')+len('.data ps\n')
    lo=text.index('\n',c)+1;hi=text.index('.enddata\n')
    assert text[c:lo].split()==params and text[:c]==a+'.data ps\n'
    assert len(text[lo:hi].strip().splitlines())==100
    a=re.sub(r'(?im)(^ccapacitor_\d+ .+? )c_CM2[ \t]*$',r'\1{c_CM2}',a)
    ops=plan.lower(a,params)
    markers=[f'__SLOT_{i}__'for i in range(92)]
    skeleton=expand.instantiate(a,params,markers,z,True).decode()
    tokens=re.split(r'__SLOT_(\d+)__',skeleton)
    assert list(map(int,tokens[1::2]))==list(range(92))
    client=P('planO/client')
    assert sha(client.read_bytes())==next(l.split()[0]for l in P('planO/client.sha256').read_text().splitlines() if l.endswith('  planO/client'))
    consts=dict(layout_sha=sha(text[:lo].encode()),tail_sha=sha(text[hi+len('.enddata\n'):].lstrip('\n').encode()),
                library_sha=sha((folder/expand.lib).read_bytes()),exec_sha=sha(client.read_bytes()),libname=expand.lib)
    s=''.join('constexpr char '+n+'[]='+json.dumps(t)+';\n' for n,t in consts.items())
    s+='static const char* const segments[]={\n'+',\n'.join(map(json.dumps,tokens[::2]))+'\n};\n'
    s+='constexpr Bind binding[]={\n'+',\n'.join('{'+json.dumps(n)+',{'+','.join(map(str,k))+'}}'for n,*k in ops)+'\n};\n'
    opts=spec['select']('tail15pDC')['extra']
    assert dict(opts,H2_KF='2')==spec['select']('tail15pDCcheck')['extra']
    s+='static const char* const settings[][2]={\n'+',\n'.join('{"'+k+'","'+v+'"}' for k,v in opts.items())+'\n};\n'
    P(dest).write_text(s)
    print('SCHEMA',len(ops),len(params),len(s))
if __name__=='__main__':main(*sys.argv[1:])
