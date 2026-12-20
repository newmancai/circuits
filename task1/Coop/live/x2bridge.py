"""Build an async ngspice service from X2 with the full GPU residual guard."""
from pathlib import Path
import sys
d=Path(sys.argv[1])
broker=(d/'mapped.cu').read_text()
source=Path('x2src/solve.cu').read_text()
top=source[:source.index('#include "vector.h"')]
front=source[source.index('    int ord=atoi(order);'):source.index('    double made=now();')]
front=front.replace('    Plan plan;','').replace('    vector<double> columnFactors,scaledA;','    vector<double> scaledA;')
assert 'Plan plan;' not in front and 'vector<double> columnFactors' not in front
t=broker[:broker.index('#include "kernels.cuh"')]+top+broker[broker.index('static void need('):broker.index('#define OK(')]
t+=r'''
struct Meta {int n,nz,len,ng;};
__global__ void uploadCSC(double *a,const double *v,const int *map,int m){
    int k=blockIdx.x*blockDim.x+threadIdx.x;
    if(k<m)a[k]=v[map[k]];
}
struct Model {
    Meta m{};
    vector<int> desc,rp,ci,idx;
    vector<double> columnFactors;
    Plan plan;
    int *map=nullptr;
    void load(const string&file){
        ifstream f(file,ios::binary);
        need(bool(f.read((char*)&m,sizeof(m))),"header");
        int n=m.n,nz=m.nz;
        size_t num=m.len+n+1+nz;
        desc.resize(num);
        need(bool(f.read((char*)desc.data(),num*4)),"layout");
        const int *ap=desc.data()+m.len,*ai=ap+n+1;
        string seed=file.substr(0,file.find_last_of('.'))+".seed";
        ifstream fin(seed,ios::binary);
        int dims[2];fin.read((char*)dims,8);need(dims[0]==n&&dims[1]==nz,"seed");
        vector<int> check(n+1+nz);fin.read((char*)check.data(),4*check.size());
        need(!memcmp(ap,check.data(),check.size()*4),"CSC differs");
        fin.seekg(2*n*4,ios::cur); // Ignore KLU pivot permutations and RHS.
        vector<double> ax(nz),val(nz);need(bool(fin.read((char*)ax.data(),nz*8)),"seed values");
        rp.assign(n+1,0);ci.resize(nz);idx.resize(nz);
        for(int k=0;k<nz;k++)rp[ai[k]+1]++;
        for(int i=0;i<n;i++)rp[i+1]+=rp[i];
        vector<int> off=rp;
        for(int j=0;j<n;j++)for(int k=ap[j];k<ap[j+1];k++){
            int at=off[ai[k]]++;val[at]=ax[k];ci[at]=j;idx[at]=k;
        }
        OK(cudaMalloc(&map,nz*4));OK(cudaMemcpy(map,idx.data(),nz*4,cudaMemcpyHostToDevice));
        make(n,nz,rp.data(),ci.data(),val.data());
    }
    ~Model(){if(map)cudaFree(map);}
    void make(int n,int m,int *r,int *j,double *a){
        const char *order="auto";
        int version=10,tail=0,thr=8,threads=1;
        bool sym=false;
        double begin=now();
''' + front + '''
    }
};
'''
t+=broker[broker.index('struct Lane {'):]
def replace(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
replace('require(false,"no classic ordering");return 3;','require(false,"no classic ordering");return;')
replace('return false;OK(code);','return false;need(code==cudaSuccess,"query");')
replace('struct Lane {','struct Lane {\n    Engine solver;int *check=nullptr;')
a=t.index('        OK(cudaMalloc(&d,8ULL*mod.h(STRIDE)))')
b=t.index('        cudaGraph_t cap;',a)
t=t[:a]+r'''        solver.init(mod.plan,nz,false,10,mod.rp.data(),mod.ci.data(),mod.columnFactors,false);
        need(solver.guard&&!solver.forceIr,"X2 online check");
        OK(cudaMalloc(&d,8ULL*nz));s=solver.stream;
        OK(cudaHostAlloc(&check,8,cudaHostAllocDefault));
        OK(cudaStreamBeginCapture(s,cudaStreamCaptureModeThreadLocal));
        OK(cudaMemcpyAsync(d,host,nz*8,cudaMemcpyHostToDevice,s));
        OK(cudaMemcpyAsync(solver.g.b,host+nz,n*8,cudaMemcpyHostToDevice,s));
        uploadCSC<<<(nz+255)/256,256,0,s>>>(solver.g.a,d,mod.map,nz);
        solver.launch(nullptr);
        OK(cudaMemcpyAsync(host+nz+n,solver.g.x,n*8,cudaMemcpyDeviceToHost,s));
        OK(cudaMemcpyAsync(check,solver.g.fail,8,cudaMemcpyDeviceToHost,s));
'''+t[b:]
replace('int reject=*status!=0;','int reject=(check[0]!=0 || check[1]!=0);')
replace('if(s)cudaStreamDestroy(s);','if(check)cudaFreeHost(check);')
(d/'x2live.cu').write_text(t)
