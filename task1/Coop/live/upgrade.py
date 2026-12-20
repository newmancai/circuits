from pathlib import Path
from sys import argv
s=Path('live/broker.cu').read_text()
def change(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
change('double *host=nullptr,*d=nullptr;',r'''double *host=nullptr,*d=nullptr,*mapped=nullptr;
    int *status=nullptr,nrow=0,sizein=0;
    bool staged=false;''')
change('''        OK(cudaHostRegister(ctl,bytes,cudaHostRegisterPortable));
        host=(double*)ctl+offset;''',r'''        mapped=(double*)ctl+offset;nrow=n;sizein=n+nz;
        auto code=getenv("STAGED")?cudaErrorInvalidValue:cudaHostRegister(ctl,bytes,cudaHostRegisterPortable);
        if(code==cudaSuccess){host=mapped;status=ctl+4;}
        else{
            cudaGetLastError();
            staged=true;
            OK(cudaHostAlloc(&host,(size_t(sizein)+n+1)*8,cudaHostAllocDefault));
            status=(int*)(host+sizein+n);
        }
        printf("slot staging=%d\n",int(staged));''')
change('cudaMemcpyAsync(ctl+4,bad','cudaMemcpyAsync(status,bad')
change('void submit(){busy=true;',r'''void submit(){if(staged)memcpy(host,mapped,8ULL*sizein);busy=true;''')
change('int reject=ctl[4]!=0;',r'''int reject=*status!=0;
        if(staged&&!reject)memcpy(mapped+sizein,host+sizein,8ULL*nrow);''')
change('if(ctl){cudaHostUnregister(ctl);munmap(ctl,bytes);}','if(ctl){if(staged)cudaFreeHost(host);else cudaHostUnregister(ctl);munmap(ctl,bytes);}')
Path(argv[1]+'/mapped.cu').write_text(s)
s=Path('live/experiment.py').read_text()
change("broker='broker'","broker='mapped'")
change("prefix='slots-',dir=out","prefix='h2live-',dir=('/dev/shm' if os.access('/dev/shm',os.W_OK) else out)")
Path(argv[1]+'/mapped.py').write_text(s)
