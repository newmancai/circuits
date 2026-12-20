"""Static code facts for the exported worker, not dynamic hardware counters."""
import subprocess as sp,pathlib,re,csv,hashlib
from pathlib import Path as P
def main(d,variants=None):
    rows=[]
    for width,folder,names in variants or [(8,'vnative_obj',['half_batchDC','half_batch8']),(16,'vdirect_obj',['exactDC','exactTR'])]:
        f=P(folder,'strict.o')
        nm=sp.check_output(['nm','-S',f],text=True)
        for phase,symbol in zip(('dc','tran'),names):
            n=int(re.search(r'^[0-9a-f]+ ([0-9a-f]+) T '+symbol+r'$',nm,re.M)[1],16)
            x=sp.check_output(['objdump','-d','-M','intel','--no-show-raw-insn','--disassemble='+symbol,f],text=True)
            lines=re.findall(r'^\s*[0-9a-f]+:\s*(\S.*)$',x,re.M)
            def count(pat):return sum(bool(re.search(pat,l))for l in lines)
            stack=max((int(q,16)for q in re.findall(r'sub\s+rsp,0x([a-f0-9]+)',x)),default=0)
            assert lines and stack
            r=dict(width=width,phase=phase,symbol=symbol,bytes=n,chunks_for_46=48//width,
                stack_frame=stack,instructions=len(lines),stack_refs=count(r'\[rsp'),jump_sites=count(r'^j'),
                zmm_sites=count('zmm'),ymm_sites=count('ymm'),mask_sites=count(r'\bk[0-7]\b'),
                fp_div=count(r'^vdivpd'),fp_fma=count(r'^vfn?m(add|sub)'),calls=count(r'^call'),
                worker_sha=hashlib.sha256(f.read_bytes()).hexdigest())
            print(width,phase,stack,n,len(lines),r['stack_refs'])
            rows.append(r)
    with d.open('x',newline='')as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
if __name__=='__main__':main(P('packet_code.csv'))
