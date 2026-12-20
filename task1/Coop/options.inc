// Additional accuracy configurations. Default leaves all original controls unchanged.
    const char* method=getenv("ACC_METHOD");
    if(method){
        printf("method=%s\n",method);
        if(strstr(method,"match")){
            int ma=CUDSS_MATCHING_ALG_MAX_DIAG_PRODUCT;
            OK(cudssConfigSet(cfg,CUDSS_CONFIG_MATCHING_ALG,&ma,sizeof(ma)));
        }
        if(strstr(method,"eps")){
            double e=1e-30;
            OK(cudssConfigSet(cfg,CUDSS_CONFIG_PIVOT_EPSILON,&e,sizeof(e)));
        }
        if(strstr(method,"ir")){
            int steps=3;
            OK(cudssConfigSet(cfg,CUDSS_CONFIG_IR_N_STEPS,&steps,sizeof(steps)));
        }
    }
