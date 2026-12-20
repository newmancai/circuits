 void launch(int argc,char **argv){
    (void)argc;
    const char *rank_env=getenv("H2_RANK");
    const int rank=rank_env?atoi(rank_env):-1;
    const int nstream=workers/cards;
    need(nstream>=1&&workers<=MB_MAX&&cards<=MB_MAX,"shape");
    if(rank>=0){
        need(rank<cards,"rank");
        prctl(PR_SET_PDEATHSIG,SIGTERM);
        need(getppid()==(pid_t)atoi(mandatory("H2_BROKER_PID")),"parent");
        int boardfd=attach_table(atoi(mandatory("H2_BOARD_FD")));
        tracefd=atoi(mandatory("H2_TRACE_FD"));
        start=cluster->zero;
        int devices=-1;GPU(cudaGetDeviceCount(&devices));need(devices==1,"one visible GPU per rank");
        GPU(cudaSetDevice(0));
        Station &q=cluster->station[rank];
        GPU(cudaDeviceGetPCIBusId(q.pci,sizeof q.pci,0));
        GPU(cudaHostRegister(base,nbytes,cudaHostRegisterMapped));
        q.init_ns=mbclock()-start;
        fprintf(stderr,"context rank=%d pci=%s us=%.3f\n",rank,q.pci,q.init_ns*.001);
        logs.resize(workers);
        vector<thread> threads;
        for(int i=rank;i<workers;i+=cards)threads.emplace_back(&Engine::serve,this,i);
        while(ready<nstream)this_thread::yield();
        __atomic_store_n(&q.ready,1,__ATOMIC_RELEASE);
        __atomic_fetch_add(&cluster->ready,1,__ATOMIC_RELEASE);
        for(auto &t:threads)t.join();
        GPU(cudaHostUnregister(base));
        munmap(base,nbytes);
        for(auto &records:logs)writeout(records);
        close(tracefd);munmap(cluster,sizeof(Board));close(boardfd);
        return;
    }
    const uint64_t begin=start;
    const int boardfd=(int)syscall(SYS_memfd_create,"ngspice-mb",0);
    need(boardfd>=0&&ftruncate(boardfd,sizeof(Board))==0,"memfd");
    attach_table(boardfd);
    cluster->zero=begin;
    tracefd=open(argv[5],O_CREAT|O_WRONLY|O_EXCL|O_NOFOLLOW,0600);
    need(tracefd>=0,"create trace");
    auto fdname=[](const char *n,int v){need(setenv(n,to_string(v).c_str(),1)==0,"env");};
    fdname("H2_BOARD_FD",boardfd);fdname("H2_TRACE_FD",tracefd);fdname("H2_BROKER_PID",getpid());
    string visible=mandatory("CUDA_VISIBLE_DEVICES");
    vector<pid_t> ranks;
    for(int r=0;r<cards;r++){
        size_t end=visible.find(',');string device=visible.substr(0,end);
        need(!device.empty()&&(r==cards-1||end!=string::npos),"device list");
        visible.erase(0,end==string::npos?visible.size():end+1);
        pid_t child=fork();need(child>=0,"device process");
        if(!child){
            fdname("H2_RANK",r);
            need(setenv("CUDA_VISIBLE_DEVICES",device.c_str(),1)==0,"device");
            execv("/proc/self/exe",argv);
            _exit(84);
        }
        ranks.push_back(child);
    }
    uint64_t limit=begin+20000000000ULL;
    while(__atomic_load_n(&cluster->ready,__ATOMIC_ACQUIRE)!=cards){
        for(pid_t pid:ranks){
            int rc=0;pid_t tmp=waitpid(pid,&rc,WNOHANG);
            need(tmp==0||(tmp<0&&errno==EINTR),"device setup");
        }
        need(mbclock()<limit,"start timeout");
        this_thread::sleep_for(chrono::microseconds(100));
    }
    loaded=mbclock();uint64_t maxctx=0;
    for(int i=0;i<cards;i++){
        auto &q=cluster->station[i];
        need(__atomic_load_n(&q.ready,__ATOMIC_ACQUIRE)&&q.pci[0],"rank not ready");
        for(int k=0;k<i;k++)need(strcmp(q.pci,cluster->station[k].pci)!=0,"duplicate GPU");
        maxctx=max(maxctx,q.init_ns);
    }
    fprintf(stderr,"cards=%d workers=%d ctx_ms=%.3f all_ms=%.3f clients=%d cap=%d hold=%d fixed=%d affinity=%d parallel=1\n",
         cards,workers,maxctx*1.e-6,(loaded-begin)*1.e-6,clients,cap,hold,policy,sticky);
    fflush(stderr);getchar();
    __atomic_store_n(&cluster->end,1,__ATOMIC_RELEASE);
    int err=0;
    for(pid_t pid:ranks){
        int status;pid_t t;
        do{t=waitpid(pid,&status,0);}while(t<0&&errno==EINTR);
        if(t!=pid||!WIFEXITED(status)||WEXITSTATUS(status))err++;
    }
    need(!err,"device process failed");
    uint64_t len=__atomic_load_n(&cluster->size,__ATOMIC_RELAXED);
    need(len%sizeof(Record)==0&&len>0,"invalid trace");
    struct stat info;need(!fstat(tracefd,&info)&&len==(uint64_t)info.st_size,"trace size");
    need(!close(tracefd),"close trace");
    fprintf(stderr,"finished calls=%d groups=%d wall_ms=%.4f\n",int(len/sizeof(Record)),cluster->next,(mbclock()-begin)*1.e-6);
    munmap(base,nbytes);munmap(cluster,sizeof(Board));close(boardfd);
 }
