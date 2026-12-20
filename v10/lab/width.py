"""Verify that the lowering-only control and width change share the same IR."""
from pathlib import Path as P
from clean import out
import sys,tarfile,csv,json,hashlib
def audit():
    result=[]
    for h in ('g0010','g0011'):
        with tarfile.open(h+'-wtrial.tgz')as t:
            def read(n):return t.extractfile(n).read()
            manifest=read('wide_ir/ir.sha256')
            digest=hashlib.sha256(manifest).hexdigest()
            ir={v:k for k,v in [l.split()for l in manifest.decode().splitlines()]}
            for variant in 'QRT':
                d='width'+variant+'_obj/'
                assert b'MATH_CHECK values=12582912 bad=0'in read(d+'check.log')
                text=read(d+'vector.sha256').decode()
                assert digest+'  wide_ir/ir.sha256'in text
                data=list(csv.DictReader(read(d+'code.csv').decode().splitlines()))
                assert len(data)==2
                for r in data:
                    assert int(r['width'])==(16 if variant=='T'else 8)
                    assert (int(r['zmm_sites'])>0)==(variant!='Q')
                    assert r['worker_sha']+'  '+d+'strict.o'in text
                    key='batch'if r['phase']=='tran'else 'dc'
                    result.append(dict(host=h,choice=variant,bits=256 if variant=='Q'else 512,input_ir=ir['wide_ir/'+r['width']+'-'+key+'.ll'],**r))
                print(h,variant,[x['instructions']for x in data])
    out('lab_native',result)
if __name__=='__main__':audit()
