#pragma once
#include <queue>
// Min-cost transversal on nonzero values, with costs -log(|a_ij|).
// Dual variables are maintained explicitly. On success each selected edge
// is tight and the dual is feasible up to the reported roundoff.
struct WeightedMatching{
    vector<double> u,v;
    long long scans=0;int searches=0,changes=0;
    bool solve(int n,const int*ap,const int*ai,const double*a,vector<int>&match,bool audit=false){
        const double inf=1.e100;
        vector<double> cost(ap[n]);
        u.assign(n,inf);v.assign(n,inf);
        vector<int> owner(n,-1),perm(n),freq(n),length(n);
        match.assign(n,-1);
        #pragma omp parallel for schedule(static)
        for(int i=0;i<n;i++){
            double m=inf;
            for(int k=ap[i];k<ap[i+1];k++){
                double w=a[k]!=0.?-log(abs(a[k])):inf;cost[k]=w;
                if(w<inf)length[i]++;
                m=min(m,w);
            }
            u[i]=m;
        }
        for(int i=0;i<n;i++){
            if(u[i]>=inf)return false;
            for(int k=ap[i];k<ap[i+1];k++){
                int j=ai[k];v[j]=min(v[j],cost[k]-u[i]);
            }
        }
        for(int j=0;j<n;j++)if(v[j]>=inf)return false;
        // Process singleton rows first. Prefer a tight column that has few
        // other equality edges, reducing the number of augmenting searches.
        vector<int> cnt(n+2);
        for(int i=0;i<n;i++){
            cnt[length[i]+1]++;
            for(int k=ap[i];k<ap[i+1];k++)
                if(cost[k]-u[i]<=v[ai[k]]+2.e-14)freq[ai[k]]++;
        }
        partial_sum(cnt.begin(),cnt.end(),cnt.begin());
        for(int i=0;i<n;i++)perm[cnt[length[i]]++]=i;
        for(int i:perm){
            int best=-1,score=INT_MAX;
            for(int k=ap[i];k<ap[i+1];k++){
                int j=ai[k];
                if(cost[k]-u[i]>v[j]+2.e-14)continue;
                if(owner[j]<0&&freq[j]<score){best=j;score=freq[j];}
                freq[j]--;
            }
            if(best>=0){owner[best]=i;match[i]=best;}
        }
        using Candidate=pair<double,int>;
        vector<Candidate> heap;
        vector<double> dist(n,inf);
        vector<int> pred(n),settled,touched;
        vector<unsigned char> done(n,0);
        for(int r:perm)if(match[r]<0){
            searches++;
            heap.clear();settled.clear();touched.clear();
            double shortest=inf;int target=-1;
            auto relax=[&](int i,double d){
                for(int k=ap[i];k<ap[i+1];k++){
                    int j=ai[k];if(done[j]||cost[k]>=inf)continue;
                    scans++;
                    double nd=d+max(0.,(cost[k]-u[i])-v[j]);
                    if(nd>=dist[j]||nd>=shortest)continue;
                    if(dist[j]>=inf)touched.push_back(j);
                    pred[j]=i;dist[j]=nd;
                    if(owner[j]<0){target=j;shortest=nd;}
                    else{heap.emplace_back(nd,j);push_heap(heap.begin(),heap.end(),greater<Candidate>());}
                }
            };
            relax(r,0.);
            while(!heap.empty()&&heap.front().first<shortest){
                pop_heap(heap.begin(),heap.end(),greater<Candidate>());
                auto [d,j]=heap.back();heap.pop_back();
                if(done[j]||d>dist[j])continue;
                done[j]=1;settled.push_back(j);relax(owner[j],d);
            }
            if(target<0)return false;
            u[r]+=shortest;
            for(int j:settled){
                double delta=shortest-dist[j];
                u[owner[j]]+=delta;v[j]-=delta;done[j]=0;
            }
            for(int j=target;j>=0;){
                int i=pred[j],z=match[i];
                match[i]=j;owner[j]=i;j=z;changes++;
            }
            for(int j:touched)dist[j]=inf;
        }
        double tight=0.,viol=0.,objective=0.;
        if(audit){
            for(int i=0;i<n;i++){
                bool found=false;
                for(int k=ap[i];k<ap[i+1];k++){
                    int j=ai[k];
                    double reduced=(cost[k]-u[i])-v[j];
                    viol=max(viol,-reduced);
                    if(match[i]==j){
                        if(owner[j]!=i||cost[k]>=inf)return false;
                        found=true;tight=max(tight,abs(reduced));objective+=cost[k];
                    }
                }
                if(!found)return false;
            }
            printf("certificate neglog=%.13g tight=%.5g violation=%.5g\n",objective,tight,viol);
            if(tight>1.e-9||viol>1.e-9)return false;
        }
        printf("matching roots=%d paths=%d scans=%lld\n",searches,changes,scans);
        return true;
    }
};
