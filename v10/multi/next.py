"""Use the same numerical kernels, new data placement and multi-GPU refinement."""
import sys
from pathlib import Path
d=Path(sys.argv[1])
file=d/'src'/'branch.cuh'
s=file.read_text().split('struct BranchEngine : Engine')[0]
def ch(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
ch('    void down(){','    void down(double* x){\n        Context c=this->c;c.x=x;')
ch('    Engine *e=nullptr;',r'''    Engine *e=nullptr;
    int nrhs=0,ninput=0,ninv=0;
    int *rhs=nullptr,*input=nullptr,*cache=nullptr;
    vector<int> offsets;
    Tile *fix=nullptr;
    vector<int> rootKeys,rootRhs;
    int *localKey=nullptr,*localRhs=nullptr;
    double *packedDelta=nullptr;''')
ch('        if(id){\n            vector<int> cells,out;',r'''        vector<int> inverted;
        vector<Tile> qjobs;
        for(int l=0;l<(int)p.batches.size();l++){
            offsets.push_back(qjobs.size());
            auto b=p.batches[l];
            for(int o=b.begin;o<b.finish;o++){
                int j=p.order[o];if(f.owner[j]!=id)continue;
                auto z=p.nodes[j];if(z.s>1)inverted.push_back(j);
                for(int t=0;t<max(1,z.m);t+=256)qjobs.push_back({j,t});
            }
        }
        offsets.push_back(qjobs.size());fix=e->put(qjobs);
        ninv=inverted.size();cache=e->put(inverted);
        if(id){
            vector<int> cells,out;''')
ch('            nkeys=cells.size();nsol=out.size();nwant=requests.size();',r'''            // A suffix column never referenced by this worker cannot receive
            // any update. Remove it before allocating communication buffers.
            vector<char> needed(p.n);
            for(int h=0;h<int(p.nodes.size());h++)if(f.owner[h]==id){
                auto z=p.nodes[h];for(int j=0;j<z.w-1;j++)needed[p.cols[z.ci+j]]=1;
            }
            for(int t:cells)if(t>=p.nz||needed[p.col[t]])rootKeys.push_back(t);
            cells=rootKeys;
            for(int t:cells)if(t>=p.nz)rootRhs.push_back(t);
            nrhs=rootRhs.size();rhs=e->put(rootRhs);
            // Construct compact access lists to the root's freshly scaled
            // non-zeros. Distinct components cannot modify these in parallel.
            vector<int> populated;
            if(tune("SPARSE_INPUT",1)){
                for(int i=0;i<p.n;i++){
                    bool row=f.owner[f.node[i]]==id;
                    for(int j=p.rp[i];j<p.rp[i+1];j++)
                        if(p.source[j]>=0&&(row||f.owner[f.node[p.col[j]]]==id))populated.push_back(j);
                    if(row)populated.push_back(p.nz+i);
                }
                ninput=populated.size();input=e->put(populated);
            }
            nkeys=cells.size();nsol=out.size();nwant=requests.size();''')
s+='\n#include "next.cuh"\n'
file.write_text(s)
(d/'src'/'next.cuh').write_bytes(Path('multi/next.cuh').read_bytes())
s=(d/'src'/'v.cu').read_text()
ch('future<void> cudaInit=async(launch::async,[](){OK(cudaSetDevice(0));OK(cudaFree(nullptr));});',
r'''future<void> cudaInit=async(launch::async,[](){
        int devices=tune("PEERS",1);require(devices>=1&&devices<=8,"device count");
        vector<future<void>> other;
        for(int i=1;i<devices;i++)other.push_back(async(launch::async,[i](){OK(cudaSetDevice(i));OK(cudaFree(nullptr));}));
        OK(cudaSetDevice(0));OK(cudaFree(nullptr));
        for(auto &t:other)t.get();
    });''')
(d/'src'/'v.cu').write_text(s)
