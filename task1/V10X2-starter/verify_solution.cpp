// Standalone CPU check of exported Matrix Market vectors. No solver headers.
// Scan input entries in file order, accumulate in long double. Optional single-column
// reference pairs are only for test comparisons, not an input to the solver.
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <vector>
#include <algorithm>
#include <cstdlib>
using namespace std;
static void insist(bool p,const char* message){
    if(!p){fprintf(stderr,"FAIL %s\n",message);exit(3);}
}
struct MM{
    FILE *f;
    char buf[4096];
    int n=0,m=0,z=0;
    bool arrayFile=false,symmetric=false;
    explicit MM(const char *file){
        f=fopen(file,"rb");insist(f&&fgets(buf,sizeof(buf),f),"file or header missing");
        char layout[40],data[40],sym[40],more;
        insist(sscanf(buf,"%%%%MatrixMarket matrix %39s %39s %39s %c",layout,data,sym,&more)==3,"header");
        symmetric=strcmp(sym,"symmetric")==0;
        arrayFile=strcmp(layout,"array")==0;
        insist((symmetric||strcmp(sym,"general")==0)&&(arrayFile||!strcmp(layout,"coordinate"))
               &&(!strcmp(data,"real")||!strcmp(data,"integer")),"type");
        do{insist(fgets(buf,sizeof(buf),f),"dimensions");}while(*buf=='%');
        if(arrayFile)insist(sscanf(buf,"%d%d %c",&n,&m,&more)==2,"array shape");
        else insist(sscanf(buf,"%d%d%d %c",&n,&m,&z,&more)==3&&z>=0&&z<=64000000,"coordinate shape");
        insist(n>0&&n<2000000&&m>0&&m<2000000,"size");
    }
    double entry(int& r,int& c){
        double v=0;
        insist(fscanf(f,"%d%d%lf",&r,&c,&v)==3&&r>=1&&r<=n&&c>=1&&c<=m&&isfinite(v),"coordinate");
        --r;--c;return v;
    }
    vector<double> values(int rows){
        insist(n==rows&&m<=256&&!symmetric&&int64_t(m)*n<=64000000,"vector shape");
        vector<double> out(size_t(m)*n);
        if(arrayFile){
            for(double& v:out)insist(fscanf(f,"%lf",&v)==1&&isfinite(v),"array value");
        }else for(int t=0;t<z;t++){
            int i,j;double v=entry(i,j);
            out[size_t(j)*n+i]+=v;
            insist(isfinite(out[size_t(j)*n+i]),"coordinate sum");
        }
        return out;
    }
    ~MM(){char c;insist(fscanf(f," %c",&c)==EOF&&!ferror(f),"trailing data");fclose(f);}
};
struct Item{int i,j;double a;};
int main(int argc,char **argv){
    insist(argc==4||argc==5,"A.mtx B.mtx X.mtx [single-column-reference.pair]");
    MM a(argv[1]),b(argv[2]),x(argv[3]);
    int n=a.n;insist(a.m==n&&!a.arrayFile&&a.z>0&&a.z<12000000&&b.m==x.m,"dimensions");
    auto B=b.values(n),X=x.values(n);
    vector<Item> coeff;coeff.reserve(a.z);
    vector<long double> rows(n),sum(n),absSum(n);
    for(int k=0;k<a.z;k++){
        int i,j;double v=a.entry(i,j);
        rows[i]+=abs(v);
        if(a.symmetric&&i!=j)rows[j]+=abs(v);
        coeff.push_back({i,j,v});
    }
    long double norm=*max_element(rows.begin(),rows.end());
    for(int k=0;k<b.m;k++){
        auto rhs=&B[size_t(k)*n],sol=&X[size_t(k)*n];
        for(int i=0;i<n;i++){sum[i]=-rhs[i];absSum[i]=abs(rhs[i]);}
        auto add=[&](int i,int j,double v){
            long double t=(long double)v*sol[j];sum[i]+=t;absSum[i]+=abs(t);
        };
        for(const Item& e:coeff){
            add(e.i,e.j,e.a);
            if(a.symmetric&&e.j!=e.i)add(e.j,e.i,e.a);
        }
        long double residue=0,component=0,bInf=0,xInf=0;
        for(int i=0;i<n;i++){
            insist(isfinite(sum[i])&&isfinite(absSum[i]),"accumulation");
            residue=max(residue,abs(sum[i]));
            if(absSum[i]>0)component=max(component,abs(sum[i])/absSum[i]);
            xInf=max(xInf,abs((long double)sol[i]));bInf=max(bInf,abs((long double)rhs[i]));
        }
        long double eta=residue/max(norm*xInf+bInf,1.e-300L);
        printf("col=%d eta=%.12Lg component=%.12Lg Linf=%.12Lg\n",k+1,eta,component,residue);
        insist(isfinite(eta)&&eta<=1.e-10L,"normwise backward error");
    }
    if(argc==5){
        FILE* f=fopen(argv[4],"rb");int32_t dims[2];vector<double> tmp(n);
        insist(f&&b.m==1&&fread(dims,4,2,f)==2&&dims[0]==n&&dims[1]==1,"reference dimensions");
        insist(fread(tmp.data(),8,n,f)==size_t(n)&&memcmp(B.data(),tmp.data(),size_t(n)*8)==0,"reference RHS");
        insist(fread(tmp.data(),8,n,f)==size_t(n)&&fgetc(f)==EOF&&!ferror(f),"reference X");fclose(f);
        long double d=0,w=0;
        for(int i=0;i<n;i++){
            long double y=tmp[i],r=y-X[i];w+=y*y;d+=r*r;
        }
        long double rel=sqrt(d/max(1.e-300L,w));
        printf("rel2=%.12Lg\n",rel);
        insist(isfinite(rel)&&rel<=1.e-6L,"reference error");
    }
    printf("VERIFIED n=%d cols=%d\n",n,b.m);
}
