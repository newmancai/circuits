"""Same ngspice-47 BSIM4v5 expressions as the exact V2 SIMD backend.
No waveform, reference solution or measured trajectory is used in compilation."""
from pathlib import Path as P
import sys,re,hashlib,shutil,os
import dag
def convert(s,tr=False):
    if tr:s=s.replace('export void batch8(','export void batchDC(')
    # Never silently use libdevice exp/log where the CPU escapes its fast
    # interval. The full burst is then retried on the CPU.
    s=s[s.index('static const uniform int64 VM_tail'):]
    s=s[:s.index('struct H2Mos {')]+s[s.index('#define MAX(a,b)'):]
    s=s.replace('if(!all(abs(x)<512.0d)) return raw_exp(x);',
                'if(!(abs(x)<512.0d))return nx_math_error();')
    s=s.replace('if(!all((x>=VM_L4)&(intbits(x)<0x7ff0000000000000ll)))return raw_log(x);',
                'if(!((x>=VM_L4)&(intbits(x)<0x7ff0000000000000ll)))return nx_math_error();')
    s=s.replace('@llvm.fma.v16f64','__fma_rn')
    s=re.sub(r'\b(uniform|varying)\s+','',s)
    s=s.replace('static inline','static __device__ __forceinline__')
    s=s.replace('static const int64 VM_','__device__ static const int64 VM_')
    s=s.replace('int64','long long').replace('intbits(','__double_as_longlong(').replace('doublebits(','__longlong_as_double(')
    s=re.sub(r'(?<=[0-9.])d\b','',s)
    s=re.sub(r'\babs\(','fabs(',s)
    assert s.count('export void batchDC')==1
    s=s.replace('export void batchDC(H2Mos * info, const double K[], double D[], double R[]){',
                'static __device__ __noinline__ void nx_eval(const H2Mos *info,const double *__restrict__ K,double *__restrict__ D,double *__restrict__ R,int programIndex){')
    # The host guards both the incoming and preceding load modes.
    s=s.replace('H2Mos cfg=*info;','H2Mos cfg=*info; cfg.CKTmode=info->CKTmode==0x420?0x420:0x120; cfg.CKTbypass=0;')
    assert 'export' not in s and 'raw_exp' not in s and 'raw_log' not in s
    if tr:
        s=s.replace('cfg.CKTmode=info->CKTmode==0x420?0x420:0x120;', 'cfg.CKTmode=0x101; cfg.version=0; cfg.CKTintegrateMethod=1;')
        s=re.sub(r'\b(VM_\w+|vm_\w+|DEV\w+|BSIM4v5polyDepletion|nx_eval)\b',r'tr_\1',s)
    names=re.findall(r'^#define\s+(\w+)',s,re.M)
    return s+'\n'+'\n'.join('#undef '+n for n in names)+'\n'
def main(dst):
    out=P(dst);out.mkdir(exist_ok=True)
    shutil.copyfile('planOOriginBasevec/wire.h',out/'wire.h')
    data=P('vdirect_obj/dc.ispc').read_text(encoding='latin1')
    opt=int(os.environ.get('NX_TUNE','0'))
    (out/'nxmode.h').write_text('#define NX_TUNE %d\n'%opt)
    model=convert(data)
    if opt&64:
        model+=convert(P('vdirect_obj/batch.ispc').read_text(encoding='latin1'),True)
        if opt&512:
            assert model.count('cfg.CKTmode=0x101;')==1
            model=model.replace('cfg.CKTmode=0x101;', 'cfg.CKTmode=info->CKTmode==0x2001?0x2001:0x101;')
    if opt&2:model=model.replace('__noinline__ void nx_eval','__forceinline__ void nx_eval')
    if opt&8:
        for name in ['vm_log','vm_exp']:
            model=re.sub(r'__forceinline__\s+double '+name+r'\(',r'__noinline__ double '+name+'(',model)
    if opt&16:
        model=re.sub(r'__forceinline__\s+double vm_center\(',r'__noinline__ double vm_center(',model)
    if opt&32:model=model.replace('__forceinline__ void nx_eval','__noinline__ void nx_eval')
    for name,body in [('model.cuh',model),('dag.cuh',dag.header(opt))]:
        (out/name).write_bytes(body.encode('latin1'))
        print(name,len(body),hashlib.sha256((out/name).read_bytes()).hexdigest())
if __name__=='__main__':main(sys.argv[1])
