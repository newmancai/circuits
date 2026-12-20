#pragma once
// These numbers are allocation ceilings, never achieved hardware occupancy.
template<class Fn>
static void footprint(const cudaDeviceProp &prop,const char*name,Fn f,int nt){
    cudaFuncAttributes a{};
    int resident=0;
    OK(cudaFuncGetAttributes(&a,f));
    OK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&resident,f,nt,0));
    printf("resource kernel=%s threads=%d regs=%d shared=%zu local=%zu sms=%d max_ctas=%d max_threads=%d ceiling=%.7f\n",
         name,nt,a.numRegs,a.sharedSizeBytes,a.localSizeBytes,prop.multiProcessorCount,
         resident,prop.maxThreadsPerMultiProcessor,double(nt)*resident/prop.maxThreadsPerMultiProcessor);
}
static void resourceReport(){
    cudaDeviceProp p;
    OK(cudaGetDeviceProperties(&p,0));
    footprint(p,"panel",panel<true>,128);
    footprint(p,"ownerPanel1",ownerPanel<1>,128);
    footprint(p,"ownerPanel2",ownerPanel<2>,128);
    footprint(p,"ownerPanel3",ownerPanel<3>,128);
    footprint(p,"updates",updates,128);
    footprint(p,"singleUpdate",singleUpdate<true>,128);
    footprint(p,"singleAtomic",singleUpdate<false>,128);
    footprint(p,"singleBack",singleBack<256>,256);
    footprint(p,"packedBack",packedBack,128);
    footprint(p,"flatInput",flatInput,256);
    footprint(p,"groupPanel",groupPanel,128);
    footprint(p,"groupBack",groupBack,256);
    footprint(p,"groupUpdate",groupUpdate,128);
    footprint(p,"residualCheck",checkRows<8>,128);
    footprint(p,"wideCheck",checkRows<512>,512);
    footprint(p,"splitCheck",checkRows<512,true>,512);
    footprint(p,"mergeResidual",mergeResidual,128);
    footprint(p,"segmentNorm",segmentNorm,128);
    footprint(p,"buildMap",buildMap,256);
}
