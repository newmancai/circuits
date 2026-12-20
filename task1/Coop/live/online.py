"""No prior matrix, ordering or RHS is needed for a fresh service.
Publish one real matrix atomically on tmpfs after the DC operating point.
The plan is checked against the CSC of every client before its first upload.
"""
from pathlib import Path
import sys
d=Path(sys.argv[1])
p=d/'ngspice-47/src/maths/ni/niiter.c'
s=p.read_bytes().decode('latin1')
def edit(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
edit('        if(marker)while(access(marker,F_OK)){',r'''        const char *seed=getenv("H2_INPUT");
        if(seed&&access(seed,F_OK)){
            char temp[4096];
            if(snprintf(temp,sizeof(temp),"%s.%ld",seed,(long)getpid())>=(int)sizeof(temp))exit(93);
            FILE *f=fopen(temp,"wbx");
            if(!f)exit(94);
            int dims[]={n,nz};fwrite(dims,4,2,f);
            fwrite(s->KLUmatrixAp,4,n+1,f);fwrite(s->KLUmatrixAi,4,nz,f);fwrite(s->KLUmatrixAx,8,nz,f);
            if(ferror(f)||fclose(f))exit(95);
            if(link(temp,seed)&&errno!=EEXIST)exit(96);
            unlink(temp);
        }
        if(marker)while(access(marker,F_OK)){''')
edit('    __atomic_store_n(h2ctl,1,__ATOMIC_RELEASE);','''    __atomic_store_n(h2ctl,1,__ATOMIC_RELEASE);
    if(h2ctl[7]){
        __atomic_add_fetch(h2ctl+6,1,__ATOMIC_RELEASE);
        syscall(SYS_futex,h2ctl+6,FUTEX_WAKE,1,NULL,NULL,0);
    }''')
p.write_bytes(s.encode('latin1'))
p=d/'service.cu'
s=p.read_text()
a=s.index('        ifstream f(file,ios::binary);')
b=s.index('        rp.assign(n+1,0);',a)
s=s[:a]+r'''        double started=now();
        while(access(file.c_str(),F_OK)){
            need(now()-started<45000.,"no online input");
            this_thread::sleep_for(chrono::microseconds(100));
        }
        ifstream f(file,ios::binary);
        int dims[2];need(bool(f.read((char*)dims,8)),"header");
        int n=dims[0],nz=dims[1];m.n=n;m.nz=nz;
        need(n>0&&n<2000000&&nz>=n&&nz<12000000,"dimensions");
        desc.resize(n+1+nz);
        need(bool(f.read((char*)desc.data(),desc.size()*4)),"layout");
        const int *ap=desc.data(),*ai=ap+n+1;
        need(ap[0]==0&&ap[n]==nz,"CSC");
        for(int i=0;i<n;i++)need(ap[i]<ap[i+1],"empty column");
        for(int j=0;j<nz;j++)need(ai[j]>=0&&ai[j]<n,"row bounds");
        vector<double> ax(nz),val(nz);
        need(bool(f.read((char*)ax.data(),nz*8))&&f.peek()==EOF,"first matrix");
        printf("online rows=%d nnz=%d source=active_simulation\n",n,nz);
'''+s[b:]
edit('Model mod;mod.load(file);','Model mod;mod.load(dir+"/current");')
edit('    Engine solver;int *check=nullptr;',r'''    Engine solver;int *check=nullptr;
    cudaEvent_t block=nullptr;''')
edit('        ctl[1]=n;ctl[2]=nz;ctl[3]=offset;',r'''        ctl[1]=n;ctl[2]=nz;ctl[3]=offset;ctl[7]=getenv("H2_SHARED")!=nullptr;
        OK(cudaEventCreateWithFlags(&block,cudaEventBlockingSync|cudaEventDisableTiming));''')
edit('        }else OK(cudaStreamSynchronize(s));',r'''        }else{OK(cudaEventRecord(block,s));OK(cudaEventSynchronize(block));}''')
edit('    ~Lane(){','    ~Lane(){\n        if(block)cudaEventDestroy(block);')
edit('        ready.fetch_add(1);',r'''        if(getenv("H2_SHARED")){
            vector<thread> queue;
            int low=atoi(getenv("H2_FIRST")),budget=atoi(getenv("H2_BUDGET"));
            for(int lane=0;lane<(int)lanes.size();lane++)queue.emplace_back([&,lane](){
                cpu_set_t mask;CPU_ZERO(&mask);
                for(int cpu=low;cpu<low+budget;cpu++)CPU_SET(cpu,&mask);
                need(!pthread_setaffinity_np(pthread_self(),sizeof(mask),&mask),"queue affinity");
                OK(cudaSetDevice(id));
                auto &q=lanes[lane];
                int count=0;int *counter=q.ctl+6;
                while(!quit.load(memory_order_acquire)){
                    int x=__atomic_load_n(counter,__ATOMIC_ACQUIRE);
                    if(x==count){
                        syscall(SYS_futex,counter,FUTEX_WAIT,count,nullptr,nullptr,0);
                        continue;
                    }
                    if(quit.load(memory_order_acquire))break;
                    need(x==count+1&&__atomic_load_n(q.ctl,__ATOMIC_ACQUIRE)==1,"slot sequence");
                    q.submit();q.finish(true);count=x;
                }
            });
            ready.fetch_add(1);
            while(!quit.load(memory_order_acquire))this_thread::sleep_for(chrono::milliseconds(1));
            for(auto &q:lanes){
                __atomic_add_fetch(q.ctl+6,1,__ATOMIC_RELEASE);
                syscall(SYS_futex,q.ctl+6,FUTEX_WAKE,1,nullptr,nullptr,0);
            }
            for(auto &th:queue)th.join();
            int solves=0,bad=0;
            for(auto& q:lanes){need(!q.busy,"incomplete");solves+=q.jobs;bad+=q.failed;}
            printf("worker=%d slots=%zu requests=%d fallback=%d shared=1\n",id,lanes.size(),solves,bad);
            return;
        }
        ready.fetch_add(1);''')
p=d/'online.cu'
p.write_text(s)
