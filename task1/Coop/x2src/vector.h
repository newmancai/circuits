#pragma once
// Application interface. Entries are real, dense Matrix Market arrays are
// column-major, and coordinate RHS entries are accumulated within columns.
struct RealRHS {
    int n=0,cols=0;
    vector<double> values,answers;
    void load(const char *path,int size){
        n=size;
        FILE *fp=fopen(path,"rb");
        require(fp!=nullptr,"RHS open");
        char line[2048];
        require(fgets(line,sizeof(line),fp)!=nullptr,"RHS header");
        bool dense=strstr(line,"matrix array real general")!=nullptr;
        bool integer=strstr(line,"matrix coordinate integer general")!=nullptr;
        require(dense||integer||strstr(line,"matrix coordinate real general"),"RHS must be array or coordinate real general");
        do{require(fgets(line,sizeof(line),fp)!=nullptr,"RHS dims");}while(line[0]=='%');
        int rows=0,count=0;
        require(sscanf(line,"%d%d%d",&rows,&cols,&count)==(dense?2:3)&&rows==n&&cols>0&&cols<=256&&
                size_t(n)*cols<=64000000&&count>=0&&count<=64000000,"invalid RHS dimensions");
        values.assign(size_t(n)*cols,0.);
        answers.resize(values.size());
        if(dense){
            for(double &x:values)require(fscanf(fp,"%lf",&x)==1&&isfinite(x),"RHS missing value");
        }else for(int i=0;i<count;i++){
            int row,c;double val;
            if(integer){
                char token[64],*end=nullptr;
                require(fscanf(fp,"%d%d%63s",&row,&c,token)==3,"integer RHS coordinate");
                long long u=strtoll(token,&end,10);
                require(end!=token&&!*end&&u>=-(1LL<<53)&&u<=(1LL<<53),"integer not exactly representable");
                val=double(u);
            }else require(fscanf(fp,"%d%d%lf",&row,&c,&val)==3,"real RHS coordinate");
            require(row>0&&row<=n&&c>0&&c<=cols&&isfinite(val),"invalid RHS coordinate");
            double &dst=values[size_t(c-1)*n+row-1];
            dst+=val;require(isfinite(dst),"RHS sum overflow");
        }
        char ch;
        require(fscanf(fp," %c",&ch)==EOF&&!ferror(fp),"RHS trailing data");
        fclose(fp);
    }
    void check(int col,const int *ap,const int *ai,const double *a,const double *x,double ms){
        long double resid=0,anorm=0,xnorm=0,bnorm=0,worst=0;
        for(int i=0;i<n;i++){
            require(isfinite(x[i]),"nonfinite solution");
            long double b=values[size_t(col)*n+i],r=b,row=0,t=fabsl(b);
            for(int j=ap[i];j<ap[i+1];j++){
                long double v=a[j],p=v*x[ai[j]];
                r-=p;row+=fabsl(v);t+=fabsl(p);
            }
            require(isfinite(r)&&isfinite(row)&&isfinite(t),"nonfinite validation");
            resid=max(resid,fabsl(r));anorm=max(anorm,row);xnorm=max(xnorm,fabsl(x[i]));bnorm=max(bnorm,fabsl(b));
            worst=max(worst,fabsl(r)/max(1.e-300L,t));
        }
        long double eta=resid/max(1.e-300L,anorm*xnorm+bnorm);
        printf("solution col=%d apply_ms=%.8f eta=%.10e component=%.10e\n",col+1,ms,double(eta),double(worst));
        require(isfinite(eta)&&eta<=1.e-10L,"solution residual too large");
        if(worst>1.e-10L)fprintf(stderr,"warning column %d component residual %.6e\n",col+1,double(worst));
        copy_n(x,n,answers.data()+size_t(col)*n);
    }
    void save(const char *file){
        // Open exclusively only after every column passed. Never replace an existing target.
        FILE *out=fopen(file,"wx");
        require(out!=nullptr,"choose a new, writable output path");
        fprintf(out,"%%%%MatrixMarket matrix array real general\n%d %d\n",n,cols);
        for(double v:answers)fprintf(out,"%.17g\n",v);
        bool bad=ferror(out);
        int rc=fclose(out);require(!bad&&rc==0,"solution write failed");
        printf("SOLVED n=%d cols=%d\n",n,cols);
    }
};
