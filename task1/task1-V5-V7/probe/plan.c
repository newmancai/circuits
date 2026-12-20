// CSR Crout LU with implicit unit diagonal of U. All exported permutations are new -> old.
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif
static int order(int n,const int *p,int *inv){
    for(int i=0;i<n;i++)inv[i]=-1;
    for(int i=0;i<n;i++){
        if(p[i]<0 || p[i]>=n || inv[p[i]]!=-1)return -1;
        inv[p[i]]=i;
    }
    return 0;
}
// For edge (i,k), the source U(k,:) is structurally contained in row i.
// A fixed destination interval costs one int per edge regardless of |U(k,:)|.
// Otherwise the negative encoding references a second table of discontinuous runs.
API int build(int n,const int *ap,const int *ai,const int *lp,const int *li,
 const int *up,const int *ui,const int *p,const int *q,int *r,int *d,int *col,
 int *src,int *edge,int *lev,int *rev,int *extra,int capacity,int64_t *stats,int audit){
    int *tmp=(int*)malloc((size_t)3*n*sizeof(int));
    if(!tmp)return -1;
    int *inv=tmp,*pos=tmp+n,*stamp=tmp+2*n,err=0;
    #define CHECK(test,code) do{if(!(test)){err=code;goto end;}}while(0)
    CHECK(!order(n,p,inv) && !order(n,q,inv),-2);
    for(int i=0;i<n;i++)stamp[i]=-1;
    int next=0;
    int64_t pairs=0,single=0,encoded=0,indirect=0,seg=0;
    for(int i=0;i<n;i++){
        r[i]=lp[i]+up[i];d[i]=lp[i+1]-1+up[i];r[i+1]=lp[i+1]+up[i+1];
        CHECK(lp[i+1]>lp[i] && li[lp[i+1]-1]==i,-3);
        memcpy(col+r[i],li+lp[i],(lp[i+1]-lp[i])*sizeof(int));
        if(up[i+1]>up[i])memcpy(col+d[i]+1,ui+up[i],(up[i+1]-up[i])*sizeof(int));
        lev[i]=0;
        for(int j=r[i];j<r[i+1];j++){
            int k=col[j];
            CHECK(k>=0 && k<n && (j==r[i] || k>col[j-1]),-4);
            stamp[k]=i;pos[k]=j;src[j]=-1;
        }
        for(int j=ap[p[i]];j<ap[p[i]+1];j++){
            int k=inv[ai[j]];CHECK(stamp[k]==i && src[pos[k]]<0,-5);src[pos[k]]=j;
        }
        for(int j=r[i];j<d[i];j++){
            int k=col[j],b=d[k]+1,e=r[k+1],len=e-b,id=j-up[i];
            if(lev[i]<=lev[k])lev[i]=lev[k]+1;
            pairs+=len;edge[id]=0;
            if(!len)continue;
            CHECK(stamp[col[b]]==i && stamp[col[e-1]]==i,-6);
            int z=pos[col[b]];
            if(pos[col[e-1]]-z+1==len){
                // For a trusted exact symbolic pattern, endpoint equality suffices by containment.
                if(audit)for(int t=0;t<len;t++)CHECK(col[z+t]==col[b+t],-7);
                edge[id]=z;single+=len;continue;
            }
            int start=next;
            // Encode at most 8 contiguous runs. Additional runs use guarded binary search.
            int t=b;
            while(t<e && next-start<16 && next+2<=capacity){
                CHECK(stamp[col[t]]==i,-8);
                int dst=pos[col[t]],h=t+1;
                while(h<e && dst+h-t<r[i+1] && col[dst+h-t]==col[h])h++;
                extra[next++]=dst;extra[next++]=h-t;t=h;
            }
            if(t==e){
                extra[next-1]=-extra[next-1];edge[id]=-1-start;
                encoded+=len;seg+=(next-start)/2;
            }else{
                next=start;edge[id]=INT32_MIN;indirect+=len;
                if(audit)for(int u=b;u<e;u++)CHECK(stamp[col[u]]==i,-9);
            }
        }
    }
    for(int i=n-1;i>=0;i--){
        rev[i]=0;
        for(int j=d[i]+1;j<r[i+1];j++)if(rev[i]<=rev[col[j]])rev[i]=rev[col[j]]+1;
    }
    stats[0]=pairs;stats[1]=single;stats[2]=encoded;stats[3]=indirect;stats[4]=next;stats[5]=seg;
end:free(tmp);return err;
}
static inline void axpy(double *restrict a,const double *restrict b,double v,int len){
    for(int j=0;j<len;j++)a[j]-=v*b[j];
}
// scalar reference mode uses the sparse accumulator. Packed mode replays the GPU address plan.
API int replay(int n,const int *r,const int *d,const int *col,const int *src,
 const int *edge,const int *extra,const int *p,const int *q,const double *a,
 const double *b,double *x,double *lu,double *y,int *pos,int packed,double tol){
    int nu=0;
    for(int i=0;i<n;i++){
        double mx=0.;
        for(int j=r[i];j<r[i+1];j++){
            double v=src[j]<0?0.:a[src[j]];
            if(!isfinite(v))return -1;
            mx=fmax(mx,fabs(v));lu[j]=v;pos[col[j]]=j;
        }
        if(!isfinite(mx)||mx==0)return -2;
        double s=1./mx, rhs=b[p[i]]*s;
        for(int j=r[i];j<r[i+1];j++)lu[j]*=s;
        for(int j=r[i];j<d[i];j++){
            int k=col[j],u=d[k]+1,e=r[k+1],z=edge[j-nu];
            double l=lu[j];rhs-=l*y[k];
            if(!packed || z==INT32_MIN){
                for(;u<e;u++){
                    int target=pos[col[u]];
                    if(target<=j || target>=r[i+1] || col[target]!=col[u])return -3;
                    lu[target]-=l*lu[u];
                }
            }else if(z>=0)axpy(lu+z,lu+u,l,e-u);
            else{
                int v=-1-z;
                while(u<e){
                    int dst=extra[v++],length=abs(extra[v++]);
                    axpy(lu+dst,lu+u,l,length);u+=length;
                }
            }
        }
        double pivot=lu[d[i]];
        if(!isfinite(pivot)||fabs(pivot)<=tol)return i+1;
        y[i]=rhs/pivot;
        for(int j=d[i]+1;j<r[i+1];j++)lu[j]/=pivot;
        nu+=r[i+1]-d[i]-1;
    }
    for(int i=n-1;i>=0;i--){
        double rhs=y[i];
        for(int j=d[i]+1;j<r[i+1];j++)rhs-=lu[j]*y[col[j]];
        if(!isfinite(rhs))return -4;
        x[q[i]]=y[i]=rhs;
    }
    return 0;
}
