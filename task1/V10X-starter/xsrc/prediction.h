#pragma once
// Exact level counts and union sizes for our block partition without building
// the (potentially very large) scatter table. L and U are directed.
struct Prediction {
    int depth=0,prodLevels=0,singleLevels=0,scalarLevels=0,blockCount=0,groups=0;
    long long slots=0,work=0,padded=0,blocks=0,scalars=0,target=0,traffic=0;
    double time=1.e30;
    bool evaluate(const DirectPattern&d,int tail,int threshold){
        int n=int(d.p.size());
        slots=d.l.size()+d.u.size();
        work=d.work;
        vector<int> degree(n),id(n),w,ht,link(n),rows(n),cols(n),seen(n,-1);
        for(int i=0;i<n;i++){
            for(size_t j=d.lp[i];j+1<d.lp[i+1];j++){
                int k=d.l[j];degree[k]++;link[k]|=(k+1==i);
            }
            degree[i]+=int(d.up[i+1]-d.up[i]);
            link[i]|=d.up[i+1]!=d.up[i]&&d.u[d.up[i]]==i+1;
        }
        for(int i=0;i<n;){
            int s=1;
            if(i>=n-tail)s=min(16,n-i);
            else if(degree[i]>=threshold){
                while(s<16&&i+s<n&&link[i+s-1]&&degree[i+s]>=threshold/2)s++;
                if(s<3)s=1;
            }
            fill(id.begin()+i,id.begin()+i+s,w.size());
            w.push_back(s);i+=s;
        }
        groups=w.size();ht.resize(groups);
        // L is row major: each row is counted at most once per panel.
        for(int i=0;i<n;i++){
            int h=id[i],prev=-1;
            for(size_t j=d.lp[i];j+1<d.lp[i+1];j++){
                int a=id[d.l[j]];
                if(a!=h&&a!=prev){
                    rows[a]++;ht[h]=max(ht[h],ht[a]+1);
                }
                prev=a;
            }
            // U edges from the current block must be propagated only after
            // every incoming L edge of this block has been visited.
            if(i+1==n||id[i+1]!=h){
                for(int k=i+1-w[h];k<=i;k++)for(size_t j=d.up[k];j<d.up[k+1];j++){
                    int col=d.u[j],a=id[col];
                    if(a!=h&&seen[col]!=h){
                        seen[col]=h;cols[h]++;ht[a]=max(ht[a],ht[h]+1);
                    }
                }
                depth=max(depth,ht[h]+1);
            }
        }
        vector<int> width(depth),maximum(depth),hasProduct(depth),smallest(depth,16);
        for(int h=0;h<groups;h++){
            int u=cols[h]+1,v=rows[h],l=ht[h];
            long long entries=1LL*u*v;
            if(entries>INT_MAX-1024)return false;
            width[l]++;maximum[l]=max(maximum[l],w[h]);smallest[l]=min(smallest[l],w[h]);
            hasProduct[l]|=v&&(w[h]>1||entries>512);
            if(w[h]>1){
                blockCount++;blocks+=entries*16;padded+=4096LL*((u+15)/16)*((v+15)/16);
                traffic+=16LL*(u+v+16);
            }else{scalars+=entries;traffic+=u+v+1;}
            target+=entries;
        }
        // Approximate critical latency in microseconds plus bandwidth and
        // padded work. It is used to rank candidates, never as a timing.
        time=0.;
        for(int l=0;l<depth;l++){
            bool full=smallest[l]==16;
            prodLevels+=hasProduct[l];singleLevels+=width[l]==1;scalarLevels+=maximum[l]==1;
            time+=(maximum[l]==1?4.3:full&&width[l]==1?7.1:13.5);
            time+=3.1+2.3*hasProduct[l];
        }
        time+=slots/42000.+traffic/45000.+groups/1400.+scalars/50000.+padded/2700000.;
        return true;
    }
    void print(int i,int tail)const{
        printf("model id=%d tail=%d nz=%lld work=%lld depth=%d products=%d singles=%d allscalar=%d groups=%d dense=%d block=%lld padded=%lld scalar=%lld targets=%lld score=%.6f\n",
              i,tail,slots,work,depth,prodLevels,singleLevels,scalarLevels,groups,blockCount,blocks,padded,scalars,target,time);
    }
};
