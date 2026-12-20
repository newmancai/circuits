#pragma once
// Eliminate a set of independent matched vertices in one symbolic round.
// Preserve the directed Schur pattern. Two vertices sharing an output can
// be eliminated together; only direct pivot-to-pivot couplings conflict.
struct SchurOrder{
    using Rows=vector<vector<int>>;
    Rows out,in;
    vector<int> live,prefix,weight,mark,color,slot;
    long long fill=0,updates=0;
    int passes=0,n=0;
    void init(int count,const int *ap,const int *ai,const int *match,const vector<int>&seed){
        n=count;
        vector<int> inv(n);
        for(int i=0;i<n;i++)inv[match[i]]=i;
        out.resize(n);in.resize(n);
        live=seed;
        weight.resize(n);mark.assign(n,-1);color.assign(n,0);slot.assign(n,-1);
        for(int i:seed)slot[i]=i;
        for(int i:seed){
            for(int k=ap[i];k<ap[i+1];k++){
                int j=inv[ai[k]];
                if(j!=i&&slot[j]!=-1){out[i].push_back(j);in[j].push_back(i);}
            }
        }
    }
    // Only affected rows and columns require rebuilding. Merge all selected
    // neighbors into each affected list once, independent of order.
    void advance(const vector<int>& picks){
        vector<int> touched;
        auto update=[&](Rows&adj,Rows&rev){
            touched.clear();
            for(int k:picks)for(int i:rev[k])if(mark[i]<0){mark[i]=1;touched.push_back(i);}
            for(int i:touched)mark[i]=-1;
            vector<int> tmp;
            for(int i:touched){
                tmp.clear();mark[i]=i;
                auto add=[&](int x){
                    if(mark[x]!=i){tmp.push_back(x);mark[x]=i;}
                };
                for(int j:adj[i]){
                    if(color[j]!=2)add(j);
                    else for(int k:adj[j])add(k);
                }
                if(&adj==&out)fill+=(long long)tmp.size()-adj[i].size();
                adj[i].assign(tmp.begin(),tmp.end());
                for(int j:tmp)mark[j]=-1;
                mark[i]=-1;
            }
        };
        for(int k:picks){updates+=int64_t(out[k].size())*in[k].size();fill+=in[k].size();}
        update(out,in);update(in,out);
        for(int k:picks){slot[k]=-1;prefix.push_back(k);}
        live.erase(remove_if(live.begin(),live.end(),[&](int i){return color[i]==2;}),live.end());
        for(int i:live)color[i]=0;
        ++passes;
    }
    int round(int limit,int kind,int mindrop){
        vector<int> cand,pick;
        for(int i:live){
            int64_t a=out[i].size(),b=in[i].size();
            int64_t metric=a*b;
            if(kind==1)metric=(a+b)*(a+b)/4;
            if(kind==2)metric=a*b+2*(a+b);
            if(kind==3)metric=min(a,b)*min(a,b);
            if(a==0||b==0)metric=0;
            if(metric<=limit && a*b<=max<int64_t>(limit*16LL,200000)){
                weight[i]=int(metric);cand.push_back(i);
            }
        }
        if(cand.empty())return 0;
        if(kind==4){
            for(int i:cand){
                if(weight[i]>4096)continue;
                int missing=0;
                for(int k:out[i])mark[k]=i;
                for(int r:in[i]){
                    int overlap=mark[r]==i;
                    for(int j:out[r])overlap+=mark[j]==i;
                    missing+=int(out[i].size())-overlap;
                }
                for(int k:out[i])mark[k]=-1;
                weight[i]=missing*8+weight[i];
            }
        }
        // Counting sort is stable and keeps the input locality for equal cost.
        int top=0;for(int i:cand)top=max(top,weight[i]);
        if(top<=100000){
            vector<int> ptr(top+2),sorted(cand.size());
            for(int i:cand)ptr[weight[i]+1]++;
            partial_sum(ptr.begin(),ptr.end(),ptr.begin());
            for(int i:cand)sorted[ptr[weight[i]]++]=i;
            cand.swap(sorted);
        }else stable_sort(cand.begin(),cand.end(),[&](int i,int j){return weight[i]<weight[j];});
        for(int i:cand)if(!color[i]){
            color[i]=2;pick.push_back(i);
            for(int j:in[i])color[j]=1;
            for(int j:out[i])color[j]=1;
        }
        if((int)pick.size()<mindrop){
            for(int i:live)color[i]=0;
            return 0;
        }
        advance(pick);
        return int(pick.size());
    }
    void run(int limit,int kind=0,int mindrop=8){
        while(passes<96 && round(limit,kind,mindrop)){}
        printf("reduce passes=%d eliminated=%zu residual=%zu new_fill=%lld updates=%lld\n",passes,prefix.size(),live.size(),fill,updates);
    }
    void residual(vector<int>&ptr,vector<int>&col){
        int m=live.size();ptr.resize(m+1);col.clear();
        for(int i=0;i<m;i++)slot[live[i]]=i;
        for(int i=0;i<m;i++){
            for(int j:out[live[i]])col.push_back(slot[j]);
            ptr[i+1]=col.size();
            sort(col.begin()+ptr[i],col.end());
        }
    }
};
