"""Generate a context-reuse diagnostic from the *unchanged* frozen source."""
import pathlib,sys
src=pathlib.Path('solver.cu').read_text()
pre='int main(int argc,char**argv){\n    setvbuf(stdout,NULL,_IOLBF,0);'
assert src.count(pre)==1 and src.strip().endswith('#endif\n}')
s=src.replace(pre,'static int solve_case(int argc,char**argv){').rstrip()[:-1]+r'''
    delete[] a;delete[] x;delete[] b;delete[] ref;delete[] r;delete[] j;
    return 0;
}
// Keep just one CUDA primary context. No symbolic plans, addresses,
// numeric factors or input buffers are shared between different cases.
int main(int argc,char **argv){
    setvbuf(stdout,nullptr,_IOLBF,0);
    require(argc>1,"session matrix.mtx ...");
    double t=now();OK(cudaSetDevice(0));OK(cudaFree(nullptr));
    OK(cudaDeviceSynchronize());
    double init=now()-t;
    printf("boot cost=%.6f count=%d\n",init,argc-1);
    for(int i=1;i<argc;i++){
        printf("begin %d\n",i-1);
        char mode[]="10",order[]="auto",tail[]="0",threshold[]="8",trials[]="7",seq[]="static";
        char *args[]={argv[0],argv[i],mode,order,tail,threshold,trials,seq};
        if(solve_case(8,args))return 2;
        printf("finished %d\n",i-1);
    }
    printf("SESSION wall_including_file_reads_and_validation=%.6f\n",now()-t);
}
'''
pathlib.Path(sys.argv[1]).write_text(s)
