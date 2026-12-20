    FILE *fp=fopen(file,"rb");require(fp!=nullptr,"no input");
    char line[2048];int n,nc,total;
    require(fgets(line,sizeof(line),fp)&&strstr(line,"matrix coordinate real "),"expected real coordinate");
    bool sym=strstr(line,"real symmetric");
    require(sym||strstr(line,"real general"),"expected symmetric or general");
    do {require(fgets(line,sizeof(line),fp)!=nullptr,"missing dimensions");} while(line[0]=='%');
    require(sscanf(line,"%d%d%d",&n,&nc,&total)==3&&n==nc&&n>0&&n<2000000&&total>0&&total<12000000,"size");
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
    double *a=new double[m],*x=new double[n](),*b=new double[n]();
    for(int k=0;k<m;k++){
        Entry e=input[k];r[e.i+1]++;j[k]=e.j;a[k]=e.a;
        if(k>0)require(input[k-1].i!=e.i||input[k-1].j!=e.j,"duplicate");
    }
    delete[] input;
    for(int i=0;i<n;i++)r[i+1]+=r[i];
    RealRHS inputRhs;
    inputRhs.load(argv[2],n);
    printf("user_matrix n=%d nnz=%d cols=%d\n",n,m,inputRhs.cols);
    if(n>=1000000&&!getenv("SYMBOLIC_BUDGET"))setenv("SYMBOLIC_BUDGET","275000000",0);
