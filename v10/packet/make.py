"""Use AVX-512's native eight FP64 lanes while keeping the 16-element field stride."""
from pathlib import Path as P
import sys
root=P(sys.argv[1])
for fn,name in [('dc','batchDC'),('batch','batch8'),('test','vmcheck')]:
    p=root/(fn+'.ispc')
    s=p.read_text()
    assert s.count('export void '+name+'(')==1
    assert s.count('@llvm.fma.v16f64')==1
    s=s.replace('export void '+name+'(','export void half_'+name+'(').replace('@llvm.fma.v16f64','@llvm.fma.v8f64')
    # Legacy extreme values call the same 16-lane aligned library. Initialize
    # its upper 8 arguments too, to make that slow path fully defined.
    for init in ('0.d','1.d'):
        a='unmasked {a[programIndex]='+init+';}'
        assert s.count(a)==1
        s=s.replace(a,'unmasked {a[programIndex]='+init+';a[programIndex+8]='+init+';}')
    if fn!='test':
        assert s.count('*16+programIndex]')==3
    p.write_text(s)
