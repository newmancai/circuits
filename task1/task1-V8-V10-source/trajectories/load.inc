    // Offline packed CSC. A byte-for-byte copy of b and x_KLU is used.
    // The captured solution is available exclusively to verify().
    FILE *ff=fopen(argv[1],"rb");int hdr[5];
    require(ff&&fread(hdr,4,5,ff)==5&&hdr[0]==0x53504931,"frames header");
    const int n=hdr[1],m=hdr[2],ni=hdr[3],nf=hdr[4];
    const bool sym=false;
    require(n>0&&n<=20000&&m>0&&m<=150000&&ni>=1&&ni<=100&&nf>=ni&&nf<=5000,"frame shape");
    std::vector<int> ends(ni),csc(n+1),rows(m),map(m);
    auto getints=[&](std::vector<int> &v){require(fread(v.data(),4,v.size(),ff)==v.size(),"frame indices");};
    getints(ends);getints(csc);getints(rows);
    require(ends.back()==nf&&csc[0]==0&&csc[n]==m,"frame indexes");
    for(int h=1;h<ni;h++)require(ends[h]>ends[h-1],"empty instance");
    int *r=new int[n+1](),*j=new int[m];
    for(int ix:rows){require(ix>=0&&ix<n,"CSC row");r[ix+1]++;}
    for(int i=0;i<n;i++)r[i+1]+=r[i];
    std::vector<int> pos(r,r+n);
    for(int col=0;col<n;col++){
        require(csc[col+1]>=csc[col]&&csc[col+1]<=m,"CSC ptr");
        for(int k=csc[col];k<csc[col+1];k++){
            int row=rows[k],idx=pos[row]++;
            require(idx==r[row]||j[idx-1]<col,"duplicate in CSC");
            map[idx]=k;j[idx]=col;
        }
    }
    size_t stride=size_t(m)+2*n;
    std::vector<double> values(nf*stride);
    require(fread(values.data(),8,values.size(),ff)==values.size()&&fgetc(ff)==EOF,"frame values");
    fclose(ff);
    double *a=new double[m],*b=new double[n],*x=new double[n]();
    const double *ref=nullptr,*ax=nullptr;
    int current=-1;
    auto prepareFrame=[&](int h){
        current=h;
        ax=values.data()+stride*h;
        for(int t=0;t<m;t++)a[t]=ax[map[t]];
        std::copy_n(ax+m,n,b);ref=ax+m+n;
    };
    prepareFrame(0);
    printf("input n=%d m=%d ni=%d nf=%d\n",n,m,ni,nf);
    auto verify=[&](double ms=-1.){
        long double rm=0,am=0,bm=0,xm=0,err=0,norm=0,cmp=0;
        for(int i=0;i<n;i++){
            require(std::isfinite(x[i])&&std::isfinite(ref[i]),"nonfinite solution");
            long double residual=-b[i],row=0,den=fabsl(b[i]);
            for(int t=r[i];t<r[i+1];t++){
                long double aa=a[t],p=aa*x[j[t]];
                residual+=p;row+=fabsl(aa);den+=fabsl(p);
            }
            long double dx=(long double)x[i]-ref[i];
            err+=dx*dx;norm+=(long double)ref[i]*ref[i];
            cmp=std::max(cmp,fabsl(residual)/std::max(1.e-300L,den));
            rm=std::max(rm,fabsl(residual));am=std::max(am,row);
            bm=std::max(bm,fabsl(b[i]));xm=std::max(xm,fabsl(x[i]));
        }
        double eta=double(rm/std::max(am*xm+bm,1.e-300L)),rel=double(sqrtl(err/std::max(norm,1.e-300L)));
        int instance=std::upper_bound(ends.begin(),ends.end(),current)-ends.begin();
        if(ms>=0)printf("frame i=%d instance=%d ms=%.9f eta=%.10g rel2=%.10g component=%.10g\n",current,instance,ms,eta,rel,double(cmp));
        if(!(eta<=1.e-10&&rel<=1.e-6))fprintf(stderr,"error i=%d eta=%.8g rel=%.8g\n",current,eta,rel);
        require(eta<=1.e-10&&rel<=1.e-6,"frame verification");
    };
