    Engine engine;
    bool pinned=version>=7&&!getenv("PAGEABLE");
    if(pinned){
        OK(cudaHostRegister(a,m*8,cudaHostRegisterDefault));
        OK(cudaHostRegister(b,n*8,cudaHostRegisterDefault));
        OK(cudaHostRegister(x,n*8,cudaHostRegisterDefault));
    }
    engine.init(plan,m,version>=6&&!getenv("NO_GRAPH"),version,r,j,columnFactors,rescue);
    double ready=now();
    try {engine.solve(a,m,b,x,true);}
    catch(const Replan&){
        if(pinned){
            OK(cudaHostUnregister(a));OK(cudaHostUnregister(b));OK(cudaHostUnregister(x));
        }
        throw;
    }
    double first=now()-begin;
    engine.samples.dump(-1);
    printf("cold init_ms=%.6f first_ms=%.6f\n",ready-made,first);
    verify();
    vector<double> orig(a,a+m),xref(ref,ref+n),resident,transfer;
    // Separate sensitivity diagnostic. Keep the original manufactured check
    // as the primary result. This optional run instead compares solutions of
    // the same rounded b against an independently computed CPU solution.
    FILE *rounded=nullptr;
    if(const char *path=getenv("ROUNDED_REFERENCE")){
        require(perturb&&trials==7,"rounded reference requires perturb 7");
        rounded=fopen(path,"rb");require(rounded,"rounded reference open");
    }
    for(int it=-2;it<trials;it++){
        if(scaled||perturb){
            uint32_t seed=uint32_t(it+4)*2654435761u;
            for(int i=0;i<n;i++)ref[i]=xref[i]*(1.+((seed^(i*2246822519u))%31)*.0001);
            normA=normb=0;
            for(int i=0;i<n;i++){
                double sum=0;b[i]=0;
                for(int t=r[i];t<r[i+1];t++){
                    double mul=scaled?ldexp(1.,int((seed+uint32_t(i))%5)-2+int((seed+uint32_t(j[t]))%3)-1):
                        1.+(int(((seed^(t*2246822519u))>>20)&255)-127)*1.e-10;
                    a[t]=orig[t]*mul;sum+=fabs(a[t]);b[i]+=a[t]*ref[j[t]];
                }
                normA=fmax(normA,sum);normb=fmax(normb,fabs(b[i]));
            }
        }
        if(rounded){
            vector<double> known(b,b+n);
            require(fread(known.data(),8,n,rounded)==size_t(n)&&!memcmp(known.data(),b,8*n),"rounded RHS mismatch");
            require(fread(ref,8,n,rounded)==size_t(n),"rounded solution");
        }
        double t=now();engine.solve(a,m,b,x,true);double io=now()-t;verify();engine.samples.dump((it+2)*2);
        if(rounded){
            double err=0,mag=0;
            uint32_t seed=uint32_t(it+4)*2654435761u;
            for(int i=0;i<n;i++){
                double actual=xref[i]*(1.+((seed^(i*2246822519u))%31)*.0001);
                err+=(x[i]-actual)*(x[i]-actual);mag+=actual*actual;
            }
            printf("rounded_check trial=%d to_manufactured=%.10g\n",it,sqrt(err/mag));
        }
        t=now();engine.solve(a,m,b,x,false);double res=now()-t;engine.read(x);verify();
        engine.samples.dump((it+2)*2+1);
        if(it>=0){resident.push_back(res);transfer.push_back(io);}
        printf("trial %d io=%.6f resident=%.6f\n",it,io,res);
    }
    if(rounded){require(fgetc(rounded)==EOF,"rounded input size");fclose(rounded);}
    engine.probe(a,m,b,x);verify();
    if(getenv("OCC"))resourceReport();
    if(pinned){
        OK(cudaHostUnregister(a));OK(cudaHostUnregister(b));OK(cudaHostUnregister(x));
    }
    sort(resident.begin(),resident.end());sort(transfer.begin(),transfer.end());
    printf("PASS version=%d seq=%s order=%d threshold=%d tail=%d first=%.6f io=%.6f resident=%.6f proxy=%.6f\n",version,seq,ip[2],thr,tail,first,transfer[trials/2],resident[trials/2],transfer[trials/2]+.005*first);
