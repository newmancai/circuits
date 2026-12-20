#include "collect.cuh"
static void readBlock(FILE *f,void *dst,size_t n){if(fread(dst,n,1,f)!=1)throw std::runtime_error("truncated");}
static int getTag(FILE *f){int v;readBlock(f,&v,4);return v;}
struct Set{
    vector<NsLayout> layout;
    vector<NsState> seed;
    vector<NsCheck> check;
    vector<int> ids,offset,capacity;
    void add(string name){
        FILE *f=fopen(name.c_str(),"rb");assert(f&&getTag(f)==NS_MAGIC);
        NsLayout l;readBlock(f,&l,sizeof(l));layout.push_back(l);
        int record=getTag(f);
        while(record==NS_START){
            NsState s;readBlock(f,&s,sizeof(s));
            int from=(int)check.size();
            while((record=getTag(f))==NS_REF){
                NsCheck u;readBlock(f,&u,sizeof(u));
                assert(u.seq==s.seq&&u.it==s.step+1+(int)check.size()-from);
                check.push_back(u);
            }
            if(from<(int)check.size()){
                ids.push_back(layout.size()-1);capacity.push_back(s.limit);
                s.limit=(int)check.size()-from;assert(s.limit<=capacity.back());
                seed.push_back(s);offset.push_back(from);
            }
        }
        assert(record==NS_END&&fgetc(f)==EOF);fclose(f);
    }
    void load(string folder){
        vector<string> names;
        for(auto const &f:std::filesystem::directory_iterator(folder))if(f.path().extension()==".bin")names.push_back(f.path().string());
        std::sort(names.begin(),names.end());
        for(auto &f:names)add(f);
        offset.push_back(check.size());
        assert(!seed.empty());
        printf("INPUT rows=%zu seeds=%zu references=%zu\n",layout.size(),seed.size(),check.size());fflush(stdout);
    }
};
static int first(const double *x,const double *y,int n){
    for(int i=0;i<n;i++)if(memcmp(x+i,y+i,8)!=0)return i;
    return -1;
}
static void inspect(const Set &ds,const vector<NsCheck>&got,const vector<NxWork>&work,const char *dst){
    std::ofstream o(dst);
    o<<"case,seq,step,limit,reference,rounds,rc,equal_prefix,first_bad,hd,hr,noncon,raw_index,x_index,layout,raw_equal,x_equal\n";
    int errors=0,exact=0,compared=0,component[6]={},rc[32]={},complete=0,usable=0,proved=0;
    double high=0.;
    for(int i=0;i<(int)ds.ids.size();i++){
        const NsState &s=ds.seed[i];const auto &w=work[i];
        int a=ds.offset[i],b=ds.offset[i+1],z=a+w.rounds+(w.rc!=0);
        assert(z<=b&&w.rc>=0&&w.rc<32);rc[w.rc]++;
        const int id=ds.layout[ds.ids[i]].idx;
        int prefix=0,bad=-1,md=0,mr=0,mn=0,ar=-1,ax=-1,rawct=0,xct=0;
        bool valid=true;
        for(int j=a;j<z;j++){
            const auto &p=ds.check[j],&q=got[j];
            assert(p.seq==q.seq&&p.it==q.it);
            int d=p.hd!=q.hd,r=p.hr!=q.hr,c=p.noncon!=q.noncon;
            int ir=first(p.raw,q.raw,NR),ix=first(p.x,q.x,NN);
            bool error=d||r||c||ir>=0||ix>=0;
            rawct+=ir<0;xct+=ix<0;compared++;
            if(!error)exact++;
            if(!p.special)valid=false;
            if(q.special==0)proved++;
            if(error&&bad<0){
                if(errors<10){
                    printf("DIFF row=%d call=%d it=%d diag=%a d=%d r=%d noncon=%d/%d layout=%d status=%d raw=%d",id,p.seq,p.it,s.diag,d,r,p.noncon,q.noncon,p.special,q.special,ir);
                    if(ir>=0)printf(" %a %a",p.raw[ir],q.raw[ir]);
                    printf(" x=%d",ix);
                    if(ix>=0)printf(" %a %a",p.x[ix],q.x[ix]);
                    puts("");
                }
                md=d;mr=r;mn=c;ar=ir;ax=ix;
                component[0]+=d;component[1]+=r;component[2]+=c;component[3]+=ir>=0;component[4]+=ix>=0;component[5]+=!p.special;
                errors++;bad=j-a;
            }
            if(!error&&bad<0)prefix++;
            for(int k=0;k<NN;k++)high=std::max(high,std::abs(p.x[k]-q.x[k]));
        }
        if(!w.rc&&valid&&w.rounds==ds.capacity[i]){complete++;if(bad<0)usable+=w.rounds;}
        o<<id<<","<<s.seq<<","<<s.step<<","<<ds.capacity[i]<<","<<s.limit<<","<<w.rounds<<","<<w.rc<<","<<prefix<<","<<bad<<","<<md<<","<<mr<<","<<mn<<","<<ar<<","<<ax<<","<<valid<<","<<rawct<<","<<xct<<"\n";
    }
    printf("CHECK tested=%d exact=%d bad_requests=%d d=%d r=%d noncon=%d raw=%d x=%d changed_layout=%d maxabs=%.9g proved=%d complete=%d usable=%d\n",
           compared,exact,errors,component[0],component[1],component[2],component[3],component[4],component[5],high,proved,complete,usable);
    for(int i=0;i<32;i++)if(rc[i])printf("EXIT code=%d jobs=%d\n",i,rc[i]);
    fflush(stdout);
}
static void perf(const Set &ds,NsLayout *l,int *ids,NsState *s,NxWork *w,int batch,int times){
    cudaEvent_t a,b;CU(cudaEventCreate(&a));CU(cudaEventCreate(&b));
    vector<NsState> inputs=ds.seed;
    std::vector<int> ix=ds.ids;
    vector<int> order;
    int steps=ds.seed[0].h.CKTmode==257?2:32;
    for(int i=0;i<(int)inputs.size();i++)if(inputs[i].limit>=steps)order.push_back(i);
    if(order.empty())return;
    for(int i=0;i<(int)inputs.size();i++){
        int k=order[i%order.size()];inputs[i]=ds.seed[k];ix[i]=ds.ids[k];inputs[i].limit=steps;
    }
    CU(cudaMemcpy(ids,ix.data(),sizeof(int)*batch,cudaMemcpyHostToDevice));
    vector<float> timings;
    for(int k=0;k<=times;k++){
        CU(cudaMemcpy(s,inputs.data(),sizeof(NsState)*batch,cudaMemcpyHostToDevice));
        CU(cudaEventRecord(a));
        nx_replay<false,true><<<batch,NX_THREADS,sizeof(NxTemp)>>>(l,ids,s,w,nullptr,nullptr);
        CU(cudaGetLastError());
        CU(cudaEventRecord(b));CU(cudaEventSynchronize(b));
        float dt;CU(cudaEventElapsedTime(&dt,a,b));if(k)timings.push_back(dt);
    }
    auto result=readback(w,batch);
    std::sort(timings.begin(),timings.end());
    double cyc[4]={};long rounds=0;
    for(auto &v:result){
        for(int j=0;j<4;j++)cyc[j]+=v.t[j];
        rounds+=v.rounds+(v.rc!=0);
    }
    double tot=std::accumulate(cyc,cyc+4,0.),us=1000.*timings[timings.size()/2];
    printf("PERF batch=%d it=%ld us=%.3f us_per_wave=%.3f per_round=%.4f model=%.2f stamp=%.2f solve=%.2f check=%.2f cycles=%.0f\n",
           batch,rounds,us,us/steps,us/rounds,100*cyc[0]/tot,100*cyc[1]/tot,100*cyc[2]/tot,100*cyc[3]/tot,tot/rounds);
    CU(cudaEventDestroy(a));CU(cudaEventDestroy(b));
}
int main(int argc,char **argv){
    if(argc<3)return 1;
    Set ds;ds.load(argv[1]);
    CU(cudaFuncSetAttribute(nx_replay<true,false>,cudaFuncAttributeMaxDynamicSharedMemorySize,sizeof(NxTemp)));
    CU(cudaFuncSetAttribute(nx_replay<false,true>,cudaFuncAttributeMaxDynamicSharedMemorySize,sizeof(NxTemp)));
    printf("TUNE %d shared=%zu\n",NX_TUNE,sizeof(NxTemp));
    int n=ds.ids.size();
    auto l=upload(ds.layout);auto ids=upload(ds.ids);auto s=upload(ds.seed);
    auto w=allocate<NxWork>(n);auto proof=allocate<NsCheck>(ds.check.size());auto off=upload(ds.offset);
    nx_replay<true,false><<<n,NX_THREADS,sizeof(NxTemp)>>>(l,ids,s,w,proof,off);
    CU(cudaGetLastError());CU(cudaDeviceSynchronize());
    inspect(ds,readback(proof,ds.check.size()),readback(w,n),argv[2]);
    for(int batch:{1,4,16,64,128,256,512})if(batch<=n)perf(ds,l,ids,s,w,batch,11);
    CU(cudaDeviceReset());
}
