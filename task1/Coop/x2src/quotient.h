#pragma once
// A symmetric matrix can have a highly nonsymmetric pivot graph after
// matching. Preserve short alternating cycles as indivisible separator units.
// This class never uses the RHS, answer, event timers or case name.
struct PivotQuotient {
    vector<vector<int>> part,g;
    vector<int> label,out,loc,dist;
    int limit=16, maxDepth=0, cuts=0,separated=0,hubCount=0,components=0;
    int weight(int i) const {return (int)part[i].size();}
    void sparseOrder(const vector<int>&s,bool nd) {
        if(s.empty())return;
        vector<int> rp(s.size()+1),idx,p(s.size());
        for(int i=0;i<int(s.size());i++)loc[s[i]]=i;
        for(int i=0;i<int(s.size());i++){
            for(int v:g[s[i]])if(loc[v]>=0)idx.push_back(loc[v]);
            sort(idx.begin()+rp[i],idx.end());rp[i+1]=int(idx.size());
        }
        if(nd)DirectedOrdering::metisOrder(rp,idx,p);
        else DirectedOrdering::amdOrder(rp,idx,p);
        for(int v:p)out.push_back(s[v]);
        for(int u:s)loc[u]=-1;
    }
    void split(const vector<int>&s,int depth){
        if(s.empty())return;
        maxDepth=max(maxDepth,depth);
        int total=0;
        for(int i:s)total+=weight(i);
        if(total<=limit||s.size()<4||depth>=28){sparseOrder(s,false);return;}
        for(int i:s){loc[i]=1;dist[i]=-1;}
        auto flood=[&](int root,vector<int>&q){
            q.clear();q.push_back(root);dist[root]=0;
            int far=root;
            for(int k=0;k<int(q.size());k++){
                int u=q[k];
                if(dist[u]>dist[far]||(dist[u]==dist[far]&&g[u].size()<g[far].size()))far=u;
                for(int v:g[u])if(loc[v]>=0&&dist[v]<0){
                    q.push_back(v);dist[v]=dist[u]+1;
                }
            }
            return far;
        };
        vector<int> q;int root=flood(s[0],q);
        if(q.size()!=s.size()){
            vector<vector<int>> cc;
            cc.push_back(move(q));
            for(int i:s)if(dist[i]<0){cc.emplace_back();flood(i,cc.back());}
            components+=int(cc.size())-1;
            for(int i:s)loc[i]=-1;
            for(auto&v:cc)split(v,depth);
            return;
        }
        int bestLevel=-1;
        double best=1e90;
        vector<int> left,right,sep;
        // Count true pivot weights in each front. A thinner cut can be
        // worth a few more rows on one side of a shallow GPU factor DAG.
        for(int pass=0;pass<3;pass++){
            for(int i:s)dist[i]=-1;
            int far=flood(root,q);
            int end=dist[far];
            if(end<=1)break;
            vector<int> w(end+1);
            for(int v:q)w[dist[v]]+=weight(v);
            for(int k=1,a=w[0];k<end;a+=w[k++]) {
                int b=total-a-w[k];
                if(min(a,b)*5<total||4*w[k]>total)continue;
                double score=w[k]*(1.+1.9*double(abs(a-b))/total)+.45*abs(a-b)/max(1.,sqrt(double(total)));
                if(score<best){
                    best=score;bestLevel=k;left.clear();right.clear();sep.clear();
                    for(int i:s)(dist[i]<k?left:dist[i]>k?right:sep).push_back(i);
                }
            }
            root=far;
        }
        for(int i:s)loc[i]=-1;
        if(bestLevel<0){sparseOrder(s,s.size()>64);return;}
        cuts++;separated+=int(sep.size());
        split(left,depth+1);split(right,depth+1);sparseOrder(sep,false);
    }
    void make(int n,const int*r,const int*j,const double*a,const vector<int>&match,
              int which,vector<int>&p,vector<int>&q){
        vector<int> owner(n,-1),perm(match);
        label.resize(n,-1);
        int fixed=0,pairs=0,larger=0,widest=0;
        auto append=[&](vector<int> v){
            for(int i:v)label[i]=int(part.size());
            if(v.size()==1)fixed++;else if(v.size()==2)pairs++;else larger++;
            widest=max(widest,int(v.size()));
            part.push_back(move(v));
        };
        // In an even alternating cycle, orient the heavier parity as
        // reciprocal pivot pairs. For odd cycles keep the transversal.
        auto coeff=[&](int i,int k){
            int z=lower_bound(j+r[i],j+r[i+1],k)-j;
            return z<r[i+1]&&j[z]==k?abs(a[z]):0.;
        };
        int orient=tune("ORIENT",0);
        for(int i=0;i<n;i++)if(label[i]<0){
            vector<int> v;
            int k=i;
            do{require(k>=0&&k<n&&label[k]==-1,"matching cycle");v.push_back(k);label[k]=-2;k=match[k];}while(k!=i);
            int m=int(v.size());
            if(m==1||m%2||tune("KEEP_CYCLES",0)){append(move(v));continue;}
            int first=0;
            if(m>2){
                double parity=0.;
                for(int h=0;h<m;h++){
                    double z=coeff(v[h],v[(h+1)%m]);
                    require(z>0.,"alternating pivot");
                    parity+=(h%2?-1.:1.)*log(z);
                }
                first=(parity<0);
            }
            for(int h=first;h<m;h+=2){
                int u=v[h],w=v[(h+1)%m];
                if(orient==1&&coeff(u,u)>coeff(w,w))swap(u,w);
                if(orient==2&&coeff(u,u)<coeff(w,w))swap(u,w);
                if(orient==3&&r[u+1]-r[u]>r[w+1]-r[w])swap(u,w);
                perm[u]=w;perm[w]=u;
                append({u,w});
            }
        }
        int n2=int(part.size());g.resize(n2);loc.assign(n2,-1);dist.resize(n2);
        for(int x=0;x<n2;x++){
            for(int i:part[x])for(int z=r[i];z<r[i+1];z++){
                int y=label[j[z]];if(y!=x)g[x].push_back(y);
            }
            auto&v=g[x];sort(v.begin(),v.end());v.erase(unique(v.begin(),v.end()),v.end());
        }
        limit=max(4,tune("LEAF",16));
        vector<int> all,late;
        vector<int> degree(n2);
        for(int i=0;i<n2;i++)degree[i]=int(g[i].size());
        nth_element(degree.begin(),degree.begin()+n2/2,degree.end());
        int cap=tune("HUB",max(48,3*degree[n2/2]+1));
        if(which==3&&!getenv("QUOTIENT")&&degree[n2/2]>=24)which=4;
        printf("cutoff median=%d hub=%d\n",degree[n2/2],cap);
        for(int i=0;i<n2;i++)(which>=3&&int(g[i].size())>=cap?late:all).push_back(i);
        hubCount=int(late.size());
        if(which==3)split(all,0);else sparseOrder(all,which==2||which==4);
        sparseOrder(late,false);
        for(int x:out)for(int i:part[x]){p.push_back(i);q.push_back(perm[i]);}
        require(p.size()==size_t(n),"quotient output");
        for(int i=0;i<n;i++){require(owner[q[i]]<0,"quotient q");owner[q[i]]=p[i];}
        printf("quotient mode=%d fixed=%d pairs=%d larger=%d widest=%d hubs=%d components=%d depth=%d cuts=%d separators=%d\n",
            which,fixed,pairs,larger,widest,hubCount,components+1,maxDepth,cuts,separated);
    }
};
