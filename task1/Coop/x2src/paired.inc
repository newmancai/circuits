    // Optional validation on a supplied RHS. A separate CPU process writes
    // (b, x_cpu) column pairs. x_cpu can only be seen by the host validator.
    if(const char *pairPath=getenv("PAIRED_RHS")){
        int ix=getenv("RHS_INDEX")?atoi(getenv("RHS_INDEX")):0,header[2];
        FILE *in=fopen(pairPath,"rb");require(in!=nullptr,"paired RHS open");
        require(fread(header,sizeof(int),2,in)==2&&header[0]==n&&ix>=0&&ix<header[1],"paired RHS header");
        require(!fseek(in,8L+16L*n*ix,SEEK_SET),"paired RHS seek");
        require(fread(b,sizeof(double),n,in)==size_t(n)&&fread(ref,sizeof(double),n,in)==size_t(n),"paired RHS data");
        fclose(in);normb=0;
        for(int i=0;i<n;i++){
            require(std::isfinite(b[i])&&std::isfinite(ref[i]),"paired RHS finite");
            normb=fmax(normb,fabs(b[i]));
        }
        printf("rhs format=provided column=%d ncols=%d\n",ix,header[1]);
    }
