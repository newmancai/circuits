#pragma once
#include "direct.h"
// Row-wise left-looking numerical checks are limited by a work budget.
// During pivot selection U columns and the accumulator keep ORIGINAL ids.
// A change of q can therefore never invalidate a previously computed U row.
struct HybridPattern : DirectPattern {
    int swapped=0,prefix=0;
    long long tested=0;
    bool checked(int n,const int* ap,const int* ai,const double* a,long long quota,
                 double tol=1.e-4,int budget=48000000){
        vector<int> inv(n),mark(n,-1),prune(n),levels(n),lower,active;
        vector<double> val,tmp(n);
        for(int i=0;i<n;i++)inv[q[i]]=i;
        up.resize(n+1);lp.resize(n+1);
        l.reserve(size_t(ap[n])*2);u.reserve(size_t(ap[n])*2);
        val.reserve(ap[n]);active.reserve(n);lower.reserve(n);
        bool numeric=quota>0;
        auto fail=[&](int row,const char *why){
            fprintf(stderr,"guard reason=%s row=%d slots=%zu visits=%lld work=%lld swaps=%d prefix=%d\n",
                    why,row,l.size()+u.size(),visits,work,swapped,prefix);
            return false;
        };
        for(int i=0;i<n;i++){
            lower.clear();active.clear();
            auto add=[&](int j){
                if(mark[j]!=i){
                    mark[j]=i;int k=inv[j];
                    if(k<i)lower.push_back(k);else active.push_back(j);
                }
            };
            for(int z=ap[p[i]];z<ap[p[i]+1];z++)add(ai[z]);
            long long terms=0;
            for(size_t h=0;h<lower.size();h++){
                int k=lower[h];
                visits+=prune[k]-up[k];terms+=up[k+1]-up[k];
                for(int z=up[k];z<prune[k];z++)add(u[z]);
            }
            if(active.empty())return fail(i,"empty_active");
            work+=terms;
            if(tested+terms>quota)numeric=false;
            double pivot=1.;
            if(numeric){
                tested+=terms;prefix++;
                sort(lower.begin(),lower.end());
                double mx=0;
                for(int z=ap[p[i]];z<ap[p[i]+1];z++)mx=max(mx,abs(a[z]));
                if(!mx)return fail(i,"empty_row");
                double rec=1./mx;
                for(int z=ap[p[i]];z<ap[p[i]+1];z++)tmp[ai[z]]=a[z]*rec;
                for(int k:lower){
                    int t=q[k];double x=tmp[t];tmp[t]=0.;
                    for(int z=up[k];z<int(up[k+1]);z++)tmp[u[z]]-=x*val[z];
                }
                // Prefer the current order unless a numerical test rejects it.
                int best=q[i];double norm=0.;
                for(int j:active)if(abs(tmp[j])>norm){norm=abs(tmp[j]);best=j;}
                if(!(norm>1e-30)||!isfinite(norm))return fail(i,"zero_schur");
                if(abs(tmp[q[i]])<max(1e-30,tol*norm)){
                    int k=inv[best];
                    swap(inv[q[i]],inv[best]);swap(q[i],q[k]);swapped++;
                }
                pivot=tmp[q[i]];
                if(!(abs(pivot)>1e-30)||!isfinite(pivot))return fail(i,"weak_pivot");
            }
            if(mark[q[i]]!=i)return fail(i,"no_diag");
            int level=levels[q[i]];
            for(int k:lower){
                level=max(level,levels[q[k]]+1);
                // Pruning is applied only once the actual pivot is known.
                // If U(k,i) and L(i,k) exist, U(i,>i) covers this suffix.
                int begin=up[k],end=prune[k];
                for(int z=begin;z<end;z++)if(u[z]==q[i]){
                    int t=begin;
                    for(int e=begin;e<end;e++)if(inv[u[e]]<=i){
                        swap(u[t],u[e]);if(numeric)swap(val[t],val[e]);t++;
                    }
                    prune[k]=t;break;
                }
            }
            levels[q[i]]=level;steps=max(steps,level+1);
            for(int j:active){
                if(j!=q[i]){
                    u.push_back(j);
                    if(numeric)val.push_back(tmp[j]/pivot);
                    levels[j]=max(levels[j],level+1);
                }
                if(numeric)tmp[j]=0.;
            }
            l.insert(l.end(),lower.begin(),lower.end());l.push_back(i);
            lp[i+1]=l.size();up[i+1]=prune[i]=u.size();
            if(l.size()+u.size()>size_t(budget)||visits>3000000000LL)return fail(i,"symbolic_budget");
        }
        #pragma omp parallel for schedule(dynamic,384)
        for(int i=0;i<n;i++){
            if(i>=prefix)sort(l.begin()+lp[i],l.begin()+lp[i+1]-1);
            for(size_t j=up[i];j<up[i+1];j++)u[j]=inv[u[j]];
            sort(u.begin()+up[i],u.begin()+up[i+1]);
        }
        printf("checked prefix=%d terms=%lld swaps=%d visits=%lld nnz=%zu work=%lld estimate_levels=%d\n",
               prefix,tested,swapped,visits,l.size()+u.size(),work,steps);
        return true;
    }
};
