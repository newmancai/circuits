import sys
from pathlib import Path
d=Path(sys.argv[1])
file=d/'src'/'branch.cuh'
t=file.read_text()
def change(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
change('struct Slice {',r'''// cudaMemcpyPeerAsync cannot be captured on the target runtime.
__global__ void pullPair(Context g,Context src,int m){
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i<m)g.a[i]=src.a[i];
    if(i<g.n)g.b[i]=src.b[i];
}
struct Slice {''')
change('''                OK(cudaMemcpyPeerAsync(e->g.a,i,g.a,0,size_t(inputSize)*8,s));
                OK(cudaMemcpyPeerAsync(e->g.b,i,g.b,0,size_t(g.n)*8,s));''',
'''                pullPair<<<(max(inputSize,g.n)+255)/256,256,0,s>>>(v.c,g,inputSize);''')
file.write_text(t)
t=Path('multi/eval.py').read_text()
change("'branches':'branch0/test'","'branches':'"+str(d)+"/test'")
(d/'run.py').write_text(t)
