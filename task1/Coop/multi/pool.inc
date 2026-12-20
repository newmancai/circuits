// Fixed quantity of genuinely different (A,b) per measurement. Data generation
// and CPU verification excluded. Every request includes the complete uploads,
// factor + forward solve, backward solve, on-device checks and the read-back.
require(!rescue&&!getenv("PAIRED_RHS")&&perturb,"pool expects perturb");
int cards=tune("PEERS",1),jobs=tune("JOBS",96),dynamic=tune("DYNAMIC",0);
int ng;OK(cudaGetDeviceCount(&ng));require(cards>0&&cards<=min(8,ng)&&jobs>=cards&&jobs<=512,"pool config");
size_t stride=(size_t(m)+2*n+127)/128*128;
double *buffer=nullptr;
OK(cudaHostAlloc(&buffer,sizeof(double)*stride*jobs,cudaHostAllocPortable));
auto expected=[&](int h,int i){uint32_t seed=(h+4)*2654435761u;return ref[i]*(1.+((seed^(i*2246822519u))%31)*.0001);};
double t0=now();
#pragma omp parallel for schedule(static)
for(int h=0;h<jobs;h++){
    uint32_t seed=(h+4)*2654435761u;
    double *A=buffer+h*stride,*B=A+m;
    for(int i=0;i<n;i++){
        double sum=0;
        for(int k=r[i];k<r[i+1];k++){
            A[k]=a[k]*(1.+(int(((seed^(k*2246822519u))>>20)&255)-127)*1.e-10);
            sum+=A[k]*expected(h,j[k]);
        }
        B[i]=sum;
    }
}
printf("requests count=%d cards=%d dynamic=%d prepared=%.6f host_bytes=%zu\n",jobs,cards,dynamic,now()-t0,stride*8*jobs);
pthread_barrier_t ready,step;
pthread_barrier_init(&ready,nullptr,cards+1);pthread_barrier_init(&step,nullptr,cards+1);
vector<thread> threads2;vector<int> chosen(jobs),service(cards),ir(cards),unmet(cards);
vector<double> duration(jobs),dt,finish(cards);
atomic<int> nextJob;
double initStart=now();
for(int id=0;id<cards;id++)threads2.emplace_back([&,id](){
    int core=atoi(getenv("BASE_CPU")?getenv("BASE_CPU"):"64")+id;
    if(cards>4&&id>=4)core=16+id-4;
    if(!getenv("NO_BIND")){
        cpu_set_t cpus;CPU_ZERO(&cpus);CPU_SET(core,&cpus);
        require(!pthread_setaffinity_np(pthread_self(),sizeof(cpus),&cpus),"pin GPU worker");
    }
    OK(cudaSetDevice(id));OK(cudaFree(nullptr));
    Engine e;
    e.init(plan,m,true,10,r,j,columnFactors,false);e.canReplan=false;
    double *wa=buffer+stride*id;
    for(int q=0;q<3;q++)e.solve(wa,m,wa+m,wa+m+n,true);
    pthread_barrier_wait(&ready);
    for(int block=0;block<trials;block++){
        int before=e.corrections,bad=e.unsatisfied;
        pthread_barrier_wait(&step);
        int count=0;
        for(int h=dynamic?nextJob.fetch_add(1):id;h<jobs;h=dynamic?nextJob.fetch_add(1):h+cards){
            double *A=buffer+stride*h,*B=A+m,*X=B+n;
            double t=now();
            e.solve(A,m,B,X,true);
            duration[h]=now()-t;chosen[h]=id;count++;
        }
        finish[id]=now();service[id]=count;ir[id]=e.corrections-before;unmet[id]=e.unsatisfied-bad;
        pthread_barrier_wait(&step);
    }
    pthread_barrier_wait(&ready);
});
pthread_barrier_wait(&ready);
printf("pool launch_ms=%.6f prepare_included=0 front_ms=%.6f\n",now()-initStart,made-begin);
for(int block=0;block<trials;block++){
    nextJob.store(0);fill(chosen.begin(),chosen.end(),-1);
    double t=now();pthread_barrier_wait(&step);pthread_barrier_wait(&step);double elapsed=now()-t;
    require(accumulate(service.begin(),service.end(),0)==jobs,"pool incomplete");
    for(int h=0;h<jobs;h++)require(chosen[h]>=0,"missed job");
    dt.push_back(elapsed);sort(duration.begin(),duration.end());
    printf("block %d wall=%.6f ips=%.6f p50=%.6f p95=%.6f corrections=%d above=%d",block,elapsed,1e3*jobs/elapsed,
           duration[jobs/2],duration[int(.95*jobs)],accumulate(ir.begin(),ir.end(),0),accumulate(unmet.begin(),unmet.end(),0));
    for(int l=0;l<cards;l++)printf(" d%d=%d,%.5f",l,service[l],finish[l]-t);
    puts("");
    // All solves include the original GPU residual checks. CPU recomputes
    // every output of the final timed pass against the manufactured answers.
}
pthread_barrier_wait(&ready);for(auto& th:threads2)th.join();
pthread_barrier_destroy(&ready);pthread_barrier_destroy(&step);
double maxEta=0,maxRel=0,maxComp=0;
#pragma omp parallel for reduction(max:maxEta,maxRel,maxComp) schedule(static)
for(int h=0;h<jobs;h++){
    double *A=buffer+h*stride,*B=A+m,*X=B+n;
    double an=0,bn=0,xn=0,sq=0,den=0,err=0,comp=0;
    for(int i=0;i<n;i++){
        double v=-B[i],w=fabs(v),sum=0;
        for(int k=r[i];k<r[i+1];k++){double p=A[k]*X[j[k]];sum+=fabs(A[k]);v+=p;w+=fabs(p);}
        require(isfinite(v)&&isfinite(w)&&isfinite(X[i]),"bad pool answer");
        an=fmax(an,sum);bn=fmax(bn,fabs(B[i]));xn=fmax(xn,fabs(X[i]));err=fmax(err,fabs(v));
        comp=fmax(comp,fabs(v)/fmax(w,1e-300));
        double y=expected(h,i);sq+=(y-X[i])*(y-X[i]);den+=y*y;
    }
    maxEta=fmax(maxEta,err/fmax(1e-300,an*xn+bn));maxRel=fmax(maxRel,sqrt(sq/den));maxComp=fmax(maxComp,comp);
}
OK(cudaFreeHost(buffer));
printf("validated count=%d eta=%.8g rel2=%.8g component=%.8g\n",jobs,maxEta,maxRel,maxComp);
require(maxEta<=1e-10&&maxRel<=1e-6,"pool residual");
sort(dt.begin(),dt.end());
printf("PASS cards=%d jobs=%d wall=%.6f ips=%.5f\n",cards,jobs,dt[trials/2],1000.*jobs/dt[trials/2]);
