void replay(){
    if(!getenv("REPLAY"))return;
    require(mode==0,"trace the unchanged engine");
    int n=g.nnz+g.n;
    Context ctx=g;
    double *ref,*mag;unsigned long long *device;
    OK(cudaMalloc(&ctx.mat,8ULL*n));OK(cudaMalloc(&ref,8ULL*n));OK(cudaMalloc(&mag,8ULL*n));OK(cudaMalloc(&device,16));
    OK(cudaMemsetAsync(ref,0,8ULL*n,stream));OK(cudaMemsetAsync(mag,0,8ULL*n,stream));
    auto clear=[&](){OK(cudaMemsetAsync(ctx.mat,0,8ULL*n,stream));};
    cudaEvent_t start,end;OK(cudaEventCreate(&start));OK(cudaEventCreate(&end));
    auto run=[&](int backend,int stage,int subset){
        for(auto w:work)if(!subset||w.solo==(subset==1))dispatch(ctx,w,backend,stage);
    };
    auto bench=[&](int backend,int stage,int subset){
        clear();run(backend,stage,subset);
        OK(cudaStreamSynchronize(stream));OK(cudaGetLastError());
        cudaGraph_t graph;cudaGraphExec_t exec;
        OK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
        run(backend,stage,subset);
        OK(cudaStreamEndCapture(stream,&graph));
        OK(cudaGraphInstantiate(&exec,graph,0ULL));OK(cudaGraphDestroy(graph));
        vector<float> times;
        for(int j=-3;j<15;j++){
            clear();OK(cudaEventRecord(start,stream));OK(cudaGraphLaunch(exec,stream));OK(cudaEventRecord(end,stream));
            OK(cudaEventSynchronize(end));
            float ms=0;OK(cudaEventElapsedTime(&ms,start,end));
            if(j>=0)times.push_back(ms);
        }
        printf("timings %d %d %d",backend,stage,subset);
        for(auto t:times)printf(" %.6f",t);puts("");
        sort(times.begin(),times.end());
        printf("bench backend=%d stage=%d subset=%d p50=%.6f p10=%.6f p90=%.6f\n",backend,stage,subset,times[7],times[1],times[13]);
        OK(cudaGraphExecDestroy(exec));
    };
    for(int k:{4,1,2,3,0}){
        clear();OK(cudaMemsetAsync(device,0,16,stream));
        run(k,1,0);
        if(k)for(auto w:work)if(w.count)validate16<<<w.count,256,0,stream>>>(g,w,u,k==4?ref:nullptr,mag,device);
        checkSums<<<(n+255)/256,256,0,stream>>>(n,ctx.mat,ref,mag,device+1);
        double status[2];
        OK(cudaMemcpyAsync(status,device,16,cudaMemcpyDeviceToHost,stream));OK(cudaStreamSynchronize(stream));
        printf("valid backend=%d raw=%.9g indexed=%.9g\n",k,status[0],status[1]);
        require(status[0]<5e-13&&status[1]<2e-11,"real replay validation");
        for(int subset=0;subset<=2;subset++){
            if(k)bench(k,0,subset);
            bench(k,1,subset);
            if(k==4)bench(k,2,subset);
        }
    }
    OK(cudaEventDestroy(end));OK(cudaEventDestroy(start));
    OK(cudaFree(ctx.mat));OK(cudaFree(ref));OK(cudaFree(mag));OK(cudaFree(device));
}
