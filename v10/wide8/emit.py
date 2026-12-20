"""Feed ISPC's vector IR to the system LLVM backend without installing a compiler.
Only prefer-vector-width and min-legal-vector-width are overridden. The same IR
can be emitted without that override as an independent backend control.
"""
from pathlib import Path as P
import ctypes as c,sys,os,re,hashlib
def emit(src,dst,bits='512',lanes='8'):
    src=P(src);dst=P(dst)
    assert bits in ('256','512')
    s=src.read_bytes()
    assert lanes in ('8','16') and ('<'+lanes+' x double>').encode() in s
    for key in ('min-legal-vector-width','prefer-vector-width'):
        pattern=('"'+key+'"="'+('256'if lanes=='8'else '512')+'"').encode()
        assert pattern in s,pattern
        if lanes=='8':s=s.replace(pattern,pattern.replace(b'256',bits.encode()))
        else:assert bits=='512'
    assert not re.search(rb'f(?:add|sub|mul|div|neg) (?:fast|reassoc|contract) ',s)
    lib=c.CDLL(os.getenv('LLVM_SHARED','libLLVM-20.so'))
    O,S,I,N,U=c.c_void_p,c.c_char_p,c.c_int,c.c_size_t,c.c_uint
    ptr=c.POINTER
    def func(name,ret,*args):
        f=getattr(lib,'LLVM'+name);f.restype=ret;f.argtypes=list(args)
        return f
    error=S()
    def ensure(rc):
        if rc:raise RuntimeError(error.value.decode(errors='replace')[:820] if error.value else 'LLVM error')
    for api in ('TargetInfo','Target','TargetMC','AsmPrinter','AsmParser'):func('InitializeX86'+api,None)()
    ctx=func('ContextCreate',O)()
    buf=func('CreateMemoryBufferWithMemoryRangeCopy',O,S,N,S)(s,len(s),b'ispc')
    mod=O()
    ensure(func('ParseIRInContext',I,O,O,ptr(O),ptr(S))(ctx,buf,c.byref(mod),c.byref(error)))
    ensure(func('VerifyModule',I,O,I,ptr(S))(mod,2,c.byref(error)))
    triple=func('GetTarget',S,O)(mod)
    target=O()
    ensure(func('GetTargetFromTriple',I,S,ptr(O),ptr(S))(triple,c.byref(target),c.byref(error)))
    tm=func('CreateTargetMachine',O,O,S,S,S,I,I,I)(target,triple,b'sapphirerapids',b'',2,2,0)
    if not tm:raise RuntimeError('target not created')
    ensure(func('TargetMachineEmitToFile',I,O,O,S,I,ptr(S))(tm,mod,os.fsencode(dst),1,c.byref(error)))
    print('emitted',src,bits,dst.stat().st_size,hashlib.sha256(s).hexdigest())
    func('DisposeTargetMachine',None,O)(tm)
    func('DisposeModule',None,O)(mod)
    func('ContextDispose',None,O)(ctx)
if __name__=='__main__':emit(*sys.argv[1:])
