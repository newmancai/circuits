    FILE *fp=fopen(file,"rb");require(fp!=nullptr,"no input");
    char line[2048];int n,nc,total;
    require(fgets(line,sizeof(line),fp)&&strstr(line,"matrix coordinate real "),"expected real coordinate");
    bool sym=strstr(line,"real symmetric");
    require(sym||strstr(line,"real general"),"expected symmetric or general");
    do {require(fgets(line,sizeof(line),fp)!=nullptr,"missing dimensions");} while(line[0]=='%');
    require(sscanf(line,"%d%d%d",&n,&nc,&total)==3&&n==nc&&n>0&&n<1000000&&total>0&&total<10000000,"size");
    Entry *input=new Entry[sym?2*total:total];
    int m=0,zeros=0;
    for(int k=0;k<total;++k){
        Entry e;
        require(fscanf(fp,"%d%d%lf",&e.i,&e.j,&e.a)==3&&e.i>=1&&e.i<=n&&e.j>=1&&e.j<=n&&isfinite(e.a),"bad entry");
        --e.i;--e.j;
        if(e.a==0){zeros+=1+(sym&&e.i!=e.j);}
        input[m++]=e;
        if(sym&&e.i!=e.j)input[m++]={e.j,e.i,e.a};
    }
    fclose(fp);
    std::sort(input,input+m,[](const Entry& a,const Entry& b){return a.i==b.i?a.j<b.j:a.i<b.i;});
    int *r=new int[n+1](),*j=new int[m];
    double *a=new double[m],*x=new double[n](),*ref=new double[n],*b=new double[n]();
    for(int i=0;i<n;i++)ref[i]=0.5+((uint32_t)i*2654435761u)/4294967296.;
    for(int k=0;k<m;k++){
        Entry e=input[k];r[e.i+1]++;j[k]=e.j;a[k]=e.a;
        if(k>0)require(input[k-1].i!=e.i||input[k-1].j!=e.j,"duplicate");
    }
    delete[] input;
    double normA=0,normb=0;
    for(int i=0;i<n;i++){
        r[i+1]+=r[i];double sum=0;
        for(int k=r[i];k<r[i+1];k++){sum+=fabs(a[k]);b[i]+=a[k]*ref[j[k]];}
        normA=fmax(normA,sum);normb=fmax(normb,fabs(b[i]));
    }
    printf("matrix=%s n=%d csr=%d zeros=%d sym=%d mode=%s order=%s\n",file,n,m,zeros,sym,mode,order);
    #include "paired.inc"
    auto verify=[&](){
        double res=0,xmax=0,err=0,den=0,component=0;
        for(int i=0;i<n;i++){
            require(isfinite(x[i]),"nonfinite solution");double v=-b[i],w=fabs(b[i]);
            for(int k=r[i];k<r[i+1];k++){double p=a[k]*x[j[k]];v+=p;w+=fabs(p);}
            require(isfinite(v)&&isfinite(w),"nonfinite residual");
            res=fmax(res,fabs(v));xmax=fmax(xmax,fabs(x[i]));component=fmax(component,fabs(v)/fmax(1e-300,w));
            err+=(x[i]-ref[i])*(x[i]-ref[i]);den+=ref[i]*ref[i];
        }
        double eta=res/fmax(1e-300,normA*xmax+normb),rel=sqrt(err/fmax(1.e-300,den));
        printf("eta=%.8g rel2=%.8g component=%.8g\n",eta,rel,component);
        require(eta<=1e-10 && rel<=1e-6,"numerical check failed");
    };
