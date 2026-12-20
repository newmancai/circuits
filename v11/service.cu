// One outstanding nonlinear load per circuit. Each slot belongs to one
// independent ngspice process. A single launch spans all selected requests.
#include <cuda_runtime.h>
#include <algorithm>
#include <thread>
#include <cstdio>
#include <cstring>
#include "protocol.h"
#include "intrinsic.cuh"
#define CUDA(x) do { auto err=(x);if(err!=cudaSuccess){fprintf(stderr,"%s %d %s\n",#x,__LINE__,cudaGetErrorString(err));exit(2);} } while(0)

__global__ void grouped(const VClass *cls,const VKey *in,VAnswer *out,int count){
    int j=blockIdx.x*blockDim.x+threadIdx.x;
    if (j<count) intrinsic(cls+in[j].id,in[j],out+j);
}
int main(int argc,char **argv){
    if(argc!=4)return 1;
    int n=atoi(argv[1]),cap=std::min(n,atoi(argv[2])),delay=atoi(argv[3]);
    if(n<1||n>MAXLANES||cap<1||delay<0)return 1;
    int fd=open(getenv("V11_PATH"),O_RDWR);
    VShared *s=vmap(fd);
    CUDA(cudaSetDevice(0));
    CUDA(cudaSetDeviceFlags(cudaDeviceScheduleBlockingSync));
    VClass *classes; VKey *input; VAnswer *output;
    CUDA(cudaMalloc(&classes,sizeof(s->classes)));
    CUDA(cudaMalloc(&input,cap*MAXROWS*sizeof(VKey)));
    CUDA(cudaMalloc(&output,cap*MAXROWS*sizeof(VAnswer)));
    size_t bytes=(char*)&s->slot[n]-(char*)s;
    CUDA(cudaHostRegister(s,bytes,cudaHostRegisterDefault));
    cudaStream_t stream;
    CUDA(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
    cudaEvent_t t[4];
    for(auto &e:t) CUDA(cudaEventCreate(&e));
    std::thread waiter([s](){getchar(); vwrite(&s->quit,1); __atomic_fetch_add(&s->work,1,__ATOMIC_RELEASE); vsignal(&s->work);});
    puts("READY");fflush(stdout);
    long long launches=0,rows=0,served=0,mixed=0,mixed_rows=0;
    int uploaded=0,cursor=0,peak=0;
    double gpu[3]={0},waiting=0,dispatch=0;
    while(!vread(&s->quit)){
        int tick=vread(&s->work);
        VSlot *jobs[MAXLANES]; int m=0,total=0,last=cursor;
        auto scan=[&](){
            m=total=0;
            for(int j=0;j<n&&m<cap;j++){
                int id=(cursor+j)%n;
                VSlot *x=&s->slot[id];
                if(!vread(&x->state))continue;
                if(x->n<=0||x->n>MAXROWS)abort();
                total+=x->n; jobs[m++]=x; last=id;
            }
        };
        scan();
        if(!m){vwait(&s->work,tick);continue;}
        double start=vnow();
        if(delay && m<cap) {
            double end=start+delay*1.e-6;
            do {
                if(vread(&s->work)!=tick){tick=vread(&s->work);scan();}
            } while(m<cap && vnow()<end);
            scan();waiting+=vnow()-start;
        }
        cursor=(last+1)%n;
        int nc=vread(&s->count);
        CUDA(cudaEventRecord(t[0],stream));
        if(nc>uploaded){
            CUDA(cudaMemcpyAsync(classes+uploaded,s->classes+uploaded,(nc-uploaded)*sizeof(VClass),cudaMemcpyHostToDevice,stream));
            uploaded=nc;
        }
        int off=0;
        for(int i=0;i<m;++i){
            auto x=jobs[i];
            CUDA(cudaMemcpyAsync(input+off,x->input,x->n*sizeof(VKey),cudaMemcpyHostToDevice,stream));
            off+=x->n;
        }
        CUDA(cudaEventRecord(t[1],stream));
        grouped<<<(total+127)/128,128,0,stream>>>(classes,input,output,total);
        CUDA(cudaGetLastError());
        CUDA(cudaEventRecord(t[2],stream));
        off=0;
        for(int i=0;i<m;++i){
            auto x=jobs[i];
            CUDA(cudaMemcpyAsync(x->output,output+off,x->n*sizeof(VAnswer),cudaMemcpyDeviceToHost,stream));
            off+=x->n;
        }
        CUDA(cudaEventRecord(t[3],stream));
        CUDA(cudaStreamSynchronize(stream));
        for(int i=0;i<m;++i){vwrite(&jobs[i]->state,0);vsignal(&jobs[i]->state);}
        for(int i=0;i<3;i++){float ms;CUDA(cudaEventElapsedTime(&ms,t[i],t[i+1]));gpu[i]+=ms;}
        dispatch+=vnow()-start; launches++; served+=m; rows+=total;
        peak=std::max(peak,m);
        if(m>1){mixed+=m; mixed_rows+=total;}
    }
    waiter.join();
    FILE *f=fopen("service.csv","w");
    fprintf(f,"launches,requests,rows,mixed_requests,mixed_rows,max_width,classes,input_B,output_B,h2d_ms,kernel_ms,d2h_ms,wait_s,dispatch_s\n");
    fprintf(f,"%lld,%lld,%lld,%lld,%lld,%d,%d,%zu,%zu,%.5f,%.5f,%.5f,%.6f,%.6f\n",
            launches,served,rows,mixed,mixed_rows,peak,uploaded,sizeof(VKey),sizeof(VAnswer),gpu[0],gpu[1],gpu[2],waiting,dispatch);
    fclose(f);
    CUDA(cudaHostUnregister(s));CUDA(cudaDeviceReset());
}
