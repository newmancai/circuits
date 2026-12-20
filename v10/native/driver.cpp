// Supported topology only. Always read 100 fresh parameter vectors.
// Pin the parent and all its descendants to the same sixteen physical cores.
#include <unistd.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <sys/stat.h>
#include <sys/prctl.h>
#include <fcntl.h>
#include <signal.h>
#include <sched.h>
#include <time.h>
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <algorithm>
#include <charconv>
#include <fstream>
#include <filesystem>
#include <limits>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <array>
#include <map>
#include <iostream>
using namespace std;
namespace fs=std::filesystem;
extern "C" unsigned char *SHA256(const unsigned char*,size_t,unsigned char*);
struct Bind { char name[128];int v[5]; };
#include "model.hpp"
static_assert(sizeof(Bind)==148 && sizeof(double)==8 && sizeof(binding)==49*sizeof(Bind) && size(segments)==93);
static void ensure(bool ok,const string& msg){if(!ok)throw runtime_error(msg);}
static unsigned long long now(){
    timespec t{};ensure(clock_gettime(CLOCK_MONOTONIC,&t)==0,"timer");
    return 1000000000ull*t.tv_sec+t.tv_nsec;
}
static string bytes(const fs::path& file){
    ifstream f(file,ios::binary|ios::ate);
    if(!f)throw runtime_error("open "+file.string());
    auto n=f.tellg();
    ensure(n>=0 && n<512*1024*1024,"file size");
    string buf((size_t)n,'\0');f.seekg(0);f.read(buf.data(),n);
    ensure(bool(f),"short read");
    return buf;
}
static void store(const fs::path& file,const string& data){
    ofstream out(file,ios::binary);
    out.write(data.data(),data.size());out.close();
    ensure(bool(out),"write "+file.string());
}
static string hash256(const string& b){
    unsigned char raw[32];
    ensure(SHA256((const unsigned char*)b.data(),b.size(),raw)!=nullptr,"digest");
    const char hex[]="0123456789abcdef";
    string s;
    for(unsigned char c:raw){s+=hex[c>>4];s+=hex[c&15];}
    return s;
}
static void env(const char *k,const string& v){ensure(setenv(k,v.c_str(),1)==0,"environment");}
static int get_cores(){
    cpu_set_t a;
    ensure(sched_getaffinity(0,sizeof a,&a)==0,"get affinity");
    string arg=getenv("CPUS")?getenv("CPUS"):"";
    int base=-1;
    if(!arg.empty()){
        size_t used;
        base=stoi(arg,&used);
        ensure(base>=0&&base<=CPU_SETSIZE-16,"mask");
        string list;
        for(int j=0;j<16;++j)list+=(j?",":"")+to_string(base+j);
        ensure(arg==list||arg==to_string(base)+"-"+to_string(base+15),"CPUS must span 16 consecutive cores");
    }
    for(int i=base<0?0:base;i<=CPU_SETSIZE-16&&(base<0||base==i);i++){
        set<string> ids;
        cpu_set_t b;CPU_ZERO(&b);
        for(int j=i;j<i+16 && CPU_ISSET(j,&a);++j){
            ifstream top("/sys/devices/system/cpu/cpu"+to_string(j)+"/topology/thread_siblings_list");
            string sib;ensure(bool(top>>sib),"CPU topology unavailable");
            ids.insert(sib);CPU_SET(j,&b);
        }
        if(ids.size()==16){
            ensure(sched_setaffinity(0,sizeof b,&b)==0,"set affinity");
            return i;
        }
    }
    throw runtime_error("16 allowed physical cores required");
}
static string prepare(const fs::path& folder,const fs::path& dest){
    string raw=bytes(folder/"public100.sp");
    string text;
    text.reserve(raw.size());
    for(size_t i=0;i<raw.size();i++){
        if(raw[i]=='\r'&&i+1<raw.size()&&raw[i+1]=='\n')continue;
        text+=raw[i];
    }
    size_t t=text.find(".data ps\n");
    ensure(t!=string::npos,"missing table");
    size_t a=text.find('\n',t+9),b=text.find(".enddata\n",t+9);
    ensure(a!=string::npos&&b!=string::npos&&a<b,"data section");a++;
    auto after=text.find_first_not_of('\n',b+9);
    ensure(after!=string::npos&&hash256(text.substr(0,a))==layout_sha&&hash256(text.substr(after))==tail_sha,"input topology, fields or analysis changed");
    string model=bytes(folder/libname);
    ensure(hash256(model)==library_sha,"model changed");
    store(dest/libname,model);
    string plan;int head[]={0x4e535047,100,92,49};
    plan.append((char*)head,sizeof head);plan.append((const char*)binding,sizeof binding);
    istringstream lines(text.substr(a,b-a));string line,deck;
    int row=0;
    while(getline(lines,line)){
        if(line.find_first_not_of(" \t")==string::npos)continue;
        ensure(row<100,"extra row");
        istringstream in(line);string token;
        for(int j=0;j<92;j++){
            ensure(bool(in>>token)&&token.size()<=64&&token.find_first_not_of("0123456789.eE+-")==string::npos,"invalid number");
            char*e=nullptr;errno=0;
            double d=strtod(token.c_str(),&e);
            ensure(e==token.c_str()+token.size()&&isfinite(d)&&d>0.0&&!errno,"unsupported numeric range");
            plan.append((char*)&d,sizeof d);
            if(!row)deck+=segments[j]+token;
        }
        ensure(!(in>>token),"extra field");row++;
    }
    ensure(row==100,"not a complete Public100 sweep");
    deck+=segments[92];
    store(dest/"001.sp",deck);store(dest/"input.plan",plan);
    return hash256(plan);
}
static void number(string& buf,double v){
    char c[64];auto a=to_chars(c,c+sizeof c,v,chars_format::scientific,16);
    ensure(a.ec==errc(),"ASCII float");
    buf.append(c,a.ptr);buf+='\t';
}
static int export_wave(const string& tag){
    string raw=bytes(tag+".raw");
    size_t sep=raw.find("Binary:\n");
    ensure(sep!=string::npos,"missing binary header");
    string hdr=raw.substr(0,sep);
    const string key="No. Points:";
    size_t pf=hdr.find(key),vf=hdr.find("Variables:\n");
    ensure(pf!=string::npos&&vf!=string::npos,"raw header");
    int n=stoi(hdr.substr(pf+key.size()));
    sep+=8;
    ensure(n>=2&&raw.size()-sep==size_t(n)*24,"wrong sample count");
    istringstream labels(hdr.substr(vf+11));
    map<string,int> index;
    string rec;
    while(getline(labels,rec)){
        int pos;string name;istringstream z(rec);
        if(z>>pos>>name){ensure(pos>=0&&pos<3,"raw field");index[name]=pos;}
    }
    const int it=index.at("time"),ix=index.at("v(v_out)"),iy=index.at("v(v_inp)");
    ensure(index.size()==3&&it!=ix&&ix!=iy&&iy!=it,"signal order");
    string rule(80,'-');
    string out="Transient Analysis\n"+rule+"\nIndex\ttime\tv(v_out)\tv(v_inp)\t\n"+rule+"\n";
    out.reserve(96*size_t(n)+256);
    double prev=0;
    for(int j=0;j<n;j++){
        double a[3];memcpy(a,raw.data()+sep+size_t(j)*24,24);
        ensure(isfinite(a[0])&&isfinite(a[1])&&isfinite(a[2])&&(j?a[it]>prev:a[it]==0.),"bad time or value");
        prev=a[it];out+=to_string(j);out+='\t';number(out,a[it]);number(out,a[ix]);number(out,a[iy]);out+='\n';
    }
    ensure(abs(prev-5.e-5)<=1.e-14,"truncated transient");
    store(tag+"_tran.out",out);
    return n;
}
static double stat_value(const string& text,const string& name){
    string p=" "+name+"=";size_t i=text.rfind(p);
    ensure(i!=string::npos,"missing "+name);
    const char* start=text.c_str()+i+p.size();char* end;
    double val=strtod(start,&end);
    ensure(end!=start&&isfinite(val),"counter "+name);
    return val;
}
struct Row{
    int id=0,slot=0,rc=0,retry=0,n=0;
    unsigned long long start=0,stop=0,first=0,exported=0;
    double eta=0.;
};
static string tag(int i){
    char s[24];snprintf(s,sizeof(s),"test_%03d",i);return s;
}
static int run(int argc,char** argv){
    unsigned long long outer=now();
    umask(077);
    ensure(argc>=2&&argc<=4,"usage: single_cpu/simulate OUTPUT [INPUT_DIR] [check]");
    bool check=argc==4;
    ensure(!check||string(argv[3])=="check","mode");
    string outname=argv[1];
    ensure(outname.size()&&outname.size()<=96&&outname[0]!='.'&&outname.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")==string::npos,"new simple directory name required");
    int firstcore=get_cores();
    vector<string> unused;
    for(char**p=environ;*p;p++){
        string k(*p);k.resize(k.find('='));
        if(k.rfind("H2_",0)==0||k.rfind("SPICE_",0)==0)unused.push_back(k);
    }
    for(auto&k:unused)unsetenv(k.c_str());
    env("H2_FIRST",to_string(firstcore));env("H2_BUDGET","16");env("H2_CLIENTS","16");env("H2_CASES","100");
    env("OMP_NUM_THREADS","1");env("FRONT_THREADS","1");env("OPENBLAS_NUM_THREADS","1");
    env("H2_SHARED","1");env("H2_BIND_IN","input.plan");
    for(auto&pair:settings)env(pair[0],pair[1]);
    if(check)env("H2_KF","2");
    fs::path original=fs::current_path(),exe=original/"planO/client",dest=original/outname;
    ensure(hash256(bytes(exe))==exec_sha,"solver digest mismatch");
    ensure(fs::create_directory(dest),"output exists");
    auto begin=now();
    string plan=prepare(argc>2?fs::path(argv[2]):fs::path("publicsrc/task2"),dest);
    auto prepared=now();
    int fd[2];ensure(pipe(fd)==0,"pipe");
    fs::current_path(dest);
    auto leader=getpid();
    auto pid=fork();ensure(pid>=0,"fork");
    if(!pid){
        if(prctl(PR_SET_PDEATHSIG,SIGKILL)||getppid()!=leader)_exit(125);
        close(fd[0]);
        if(dup2(fd[1],1)<0||dup2(fd[1],2)<0)_exit(125);
        close(fd[1]);
        execl(exe.c_str(),exe.c_str(),"-n","-b","-r","first.raw","001.sp",(char*)nullptr);
        _exit(126);
    }
    close(fd[1]);FILE *pipe_in=fdopen(fd[0],"r");ensure(pipe_in,"fdopen");
    array<Row,100> rows;
    int received=0,failed=0;string reason;
    ofstream master("master.log",ios::binary);
    char *buf=nullptr;size_t len=0;
    while(getline(&buf,&len,pipe_in)>=0){
        master<<buf;
        if(strncmp(buf,"FCASE ",6))continue;
        try{
            Row r;
            ensure(sscanf(buf+6,"%d%d%d%d%llu%llu%llu",&r.id,&r.slot,&r.rc,&r.retry,&r.start,&r.stop,&r.first)==7,"event fields");
            ensure(r.id>=1&&r.id<=100&&r.rc==0&&r.start>=begin&&r.stop>=r.start,"invalid case or failed solve");
            ensure(!rows[r.id-1].id,"duplicate result");
            r.n=export_wave(tag(r.id));r.exported=now();
            rows[r.id-1]=r;received++;
        }catch(const exception& e){failed++;reason=e.what();}
    }
    bool pipe_ok=!ferror(pipe_in);
    free(buf);fclose(pipe_in);master.close();
    int status;pid_t waited;
    do{waited=waitpid(pid,&status,0);}while(waited<0&&errno==EINTR);
    auto done=now();
    ensure(pipe_ok&&master&&waited==pid&&WIFEXITED(status)&&WEXITSTATUS(status)==0&&failed==0&&received==100,
           "simulation incomplete ("+to_string(received)+" rows) "+reason);
    int total=0,retries=0,clones=0,cuts=0;double maxeta=0;
    ofstream events("events.csv");
    events<<"idx,slot,retry,start_ns,stop_ns,retry_ns,export_ns,points,eta\n";events.precision(17);
    for(auto&r:rows){
        string log=bytes(tag(r.id)+".log");
        ensure(stat_value(log,"checked_points")==r.n&&stat_value(log,"no_solve")==0,"point verification");
        r.eta=stat_value(log,"accepted_eta");ensure(0<=r.eta&&r.eta<=1.e-10,"residual");
        if(check){
            ensure(stat_value(log,"plan_hits")==stat_value(log,"plan_shadow"),"KLU shadow");
            ensure(stat_value(log,"schedule_solve")==stat_value(log,"schedule_compared"),"solve shadow");
            ensure(stat_value(log,"state_checked")>0,"device checks");
        }
        total+=r.n;retries+=r.retry;maxeta=max(maxeta,r.eta);
        if(log.find(" share_clone=")!=string::npos)clones+=int(stat_value(log,"share_clone"));
        if(log.find(" schedule_cuts=")!=string::npos)cuts+=int(stat_value(log,"schedule_cuts"));
        events<<r.id<<','<<r.slot<<','<<r.retry<<','<<r.start<<','<<r.stop<<','<<r.first<<','<<r.exported<<','<<r.n<<','<<r.eta<<'\n';
    }
    events.close();ensure(bool(events),"events output");
    ofstream summary("timing.csv");summary.precision(17);
    summary<<"begin_ns,prepared_ns,done_ns,outer_ns,first_core,full_ms,prep_ms,points,retries,eta,clones,cuts,plan,exe,check\n";
    summary<<begin<<','<<prepared<<','<<done<<','<<outer<<','<<firstcore<<','<<(done-begin)*1.e-6<<','<<(prepared-begin)*1.e-6<<','<<total<<','<<retries<<','<<maxeta<<','<<clones<<','<<cuts<<','<<plan<<','<<exec_sha<<','<<int(check)<<'\n';
    summary.close();ensure(bool(summary),"timing output");
    printf("NATIVE_OK outputs=100 full_ms=%.6f checked=%d max_eta=%.4g retries=%d clones=%d cuts=%d\n",(done-begin)*1.e-6,total,maxeta,retries,clones,cuts);
    return 0;
}
int main(int argc,char**argv){
    try{return run(argc,argv);}catch(const exception&e){cerr<<"Simulation failed: "<<e.what()<<'\n';return 1;}
}
