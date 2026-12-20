#pragma once
#include <atomic>
#include <immintrin.h>
inline int config(const char *s,int def){
    const char *v=getenv(s);return v?atoi(v):def;
}
struct alignas(128) Gate {
    atomic<int> done{0};
};
// Slice level frontiers by cumulative work. Contiguous, narrow frontiers
// can be run serially with one barrier, preserving their internal order.
struct Schedule {
    vector<int> task,cut;
    Gate gate[48];
    vector<pair<int,int>> waits;
    vector<int> ptr;
    int teams=0,initial=0;
    void build(const vector<int>&level,const vector<long long>&cost,int threads,bool forward){
        initial=*max_element(level.begin(),level.end())+1;
        int n=level.size();
        vector<int> pos(initial+1);
        for(int x:level)pos[x+1]++;
        partial_sum(pos.begin(),pos.end(),pos.begin());
        task.resize(n);
        auto off=pos;
        for(int i=0;i<n;i++)task[off[level[i]]++]=i;
        vector<long long> work(n+1);
        for(int k=0;k<n;k++)work[k+1]=work[k]+cost[task[k]];
        int limit=forward?config("FRONT_COST",100):config("BACK_COST",200);
        auto narrow=[&](int l){
            int a=pos[l],b=pos[l+1];
            return b-a<3||work[b]-work[a]<limit;
        };
        cut.push_back(0);
        for(int l=0;l<initial;){
            int from=pos[l],to=pos[l+1];bool serial=narrow(l);l++;
            if(serial)while(l<initial&&narrow(l)){to=pos[l+1];l++;}
            long long total=work[to]-work[from];
            if(serial){
                // Single owner, do not split dependent tasks.
                for(int t=0;t<threads;t++)cut.push_back(to);
            }else{
                for(int t=1;t<threads;t++){
                    long long quota=work[from]+total*t/threads;
                    int p=int(lower_bound(work.begin()+from,work.begin()+to,quota)-work.begin());
                    if(p>from&&work[p]-quota>quota-work[p-1])p--;
                    cut.push_back(p);
                }
                cut.push_back(to);
            }
            teams++;
        }
        require(int(cut.size())==teams*threads+1,"team slice count");
    }
    // For each worker keep the most recent required release sequence per
    // producer. Never wait for this worker or for an empty producer task.
    void dependencies(const HybridPattern &d,int nt,bool forward){
        int n=task.size();
        auto &col=forward?d.l:d.u;
        auto &idx=forward?d.lp:d.up;
        vector<int> owner(n),position(n),seen(nt*nt),latest(nt);
        for(int z=0;z<teams*nt;z++)for(int j=cut[z];j<cut[z+1];j++){
            owner[task[j]]=z;position[task[j]]=j;
        }
        ptr.push_back(0);
        for(int z=0;z<teams*nt;z++){
            if(cut[z]!=cut[z+1]){
                int who=z%nt;
                fill(latest.begin(),latest.end(),0);
                for(int j=cut[z];j<cut[z+1];j++){
                    int i=task[j],end=int(idx[i+1])-int(forward);
                    for(int k=idx[i];k<end;k++){
                        int h=col[k],p=owner[h],src=p%nt;
                        if(src==who){require(position[h]<j,"local order");continue;}
                        require(p/nt<z/nt,"cyclic team edge");
                        latest[src]=max(latest[src],p/nt+1);
                    }
                }
                for(int src=0;src<nt;src++){
                    int &last=seen[who*nt+src];
                    if(latest[src]>last)waits.emplace_back(src,last=latest[src]);
                }
            }
            ptr.push_back(waits.size());
        }
    }
    void waitFor(int z){
        for(int k=ptr[z];k<ptr[z+1];k++){
            auto [src,seq]=waits[k];
            while(gate[src].done.load(memory_order_acquire)<seq)_mm_pause();
        }
    }
};
// Left-looking Crout LU with an implicit unit upper diagonal. L and U are
// retained. The first RHS update is fused into row elimination. No locks
// or atomics in the floating-point recurrence.
struct HostLU{
    Schedule f,b;
    vector<double> ell,uval,rhs,xp,piv,scales,space;
    vector<int> inv,idx,err;
    int n=0,nw=0,nt=0;
    bool dep=config("DEPENDENCIES",1),gather=config("GATHER_X",1);
    const int *ap=nullptr;
    HybridPattern *pat=nullptr;
    void prepare(int count,const int *ptr,const int *col,HybridPattern &d,int threads){
        nt=threads;pat=&d;n=count;ap=ptr;nw=((n+15)/16)*16+8;
        vector<int> lev(n);
        vector<long long> weight(n);
        inv.resize(n);idx.resize(ap[n]);err.resize(threads*16);
        for(int i=0;i<n;i++)inv[d.q[i]]=i;
        for(int i=0;i<ap[n];i++)idx[i]=inv[col[i]];
        ell.resize(d.l.size());uval.resize(d.u.size());
        rhs.resize(n);xp.resize(n);scales.resize(n);piv.resize(n);
        space.assign(size_t(nt)*nw,0.);
        for(int i=0;i<n;i++){
            int row=d.p[i];
            weight[i]=26+ap[row+1]-ap[row]+(d.up[i+1]-d.up[i]);
            for(int k=d.lp[i];k+1<int(d.lp[i+1]);k++){
                int h=d.l[k];lev[i]=max(lev[i],lev[h]+1);
                weight[i]+=5+d.up[h+1]-d.up[h];
            }
        }
        f.build(lev,weight,nt,true);
        fill(lev.begin(),lev.end(),0);
        for(int i=n-1;i>=0;i--){
            weight[i]=14+d.up[i+1]-d.up[i];
            for(int k=d.up[i];k<int(d.up[i+1]);k++)lev[i]=max(lev[i],lev[d.u[k]]+1);
        }
        b.build(lev,weight,nt,false);
        if(dep){
            f.dependencies(d,nt,true);
            b.dependencies(d,nt,false);
        }
        printf("gates dep=%d gather=%d forward=%zu backward=%zu\n",dep,gather,f.waits.size(),b.waits.size());
        printf("schedule front=%d frontteams=%d back=%d backteams=%d\n",f.initial,f.teams,b.initial,b.teams);
    }
    template<bool CORRECT>
    void apply(const double *A,const double *B,double *X){
        const int * __restrict__ p=pat->p.data(),* __restrict__ q=pat->q.data();
        const int * __restrict__ lower=pat->l.data(),* __restrict__ upper=pat->u.data();
        const size_t *lp=pat->lp.data(),*up=pat->up.data();
        double * __restrict__ L=ell.data(),* __restrict__ U=uval.data();
        double * __restrict__ y=rhs.data(),* __restrict__ x=xp.data();
        if(dep)for(int i=0;i<nt;i++){
            f.gate[i].done.store(0,memory_order_relaxed);
            b.gate[i].done.store(0,memory_order_relaxed);
        }
        #pragma omp parallel num_threads(nt)
        {
            int tid=omp_get_thread_num();
            if(omp_get_num_threads()!=nt)abort();
            int bad=0;
            double * __restrict__ w=space.data()+tid*nw;
            for(int g=0;g<f.teams;g++){
                int z=g*nt+tid;
                if(dep){
                    if(f.cut[z]==f.cut[z+1])continue;
                    f.waitFor(z);
                }
                for(int it=f.cut[z];it<f.cut[z+1];it++){
                    int i=f.task[it],r=p[i];
                    double v=B[r];
                    if(!CORRECT){
                        double mx=0.;
                        for(int k=ap[r];k<ap[r+1];k++)mx=max(mx,abs(A[k]));
                        double scale=mx>0.?1./mx:1.;
                        scales[i]=scale;
                        for(int k=ap[r];k<ap[r+1];k++)w[idx[k]]=A[k]*scale;
                        v*=scale;
                    }else v*=scales[i];
                    int end=lp[i+1]-1;
                    for(int k=lp[i];k<end;k++){
                        int h=lower[k];
                        double m;
                        if(CORRECT)m=L[k];
                        else {
                            m=L[k]=w[h];w[h]=0.;
                            int first=up[h],stop=up[h+1];
                            // Each U row has unique columns. No scatter collision.
                            #ifdef ALLOW_VECTOR
                            #pragma GCC ivdep
                            #else
                            #pragma GCC unroll 4
                            #endif
                            for(int j=first;j<stop;j++)w[upper[j]]-=m*U[j];
                        }
                        v-=m*y[h];
                    }
                    if(!CORRECT){
                        double d=L[end]=w[i];w[i]=0.;
                        if(!(abs(d)>1.e-30)||!isfinite(d)){bad=1;d=1.;}
                        double invd=piv[i]=1./d;
                        for(int j=up[i];j<int(up[i+1]);j++){
                            int c=upper[j];U[j]=w[c]*invd;w[c]=0.;
                        }
                    }
                    y[i]=v*piv[i];
                }
                if(dep)f.gate[tid].done.store(g+1,memory_order_release);
                else {
                    #pragma omp barrier
                }
            }
            #pragma omp barrier
            for(int s=0;s<b.teams;s++){
                int z=s*nt+tid;
                if(dep){
                    if(b.cut[z]==b.cut[z+1])continue;
                    b.waitFor(z);
                }
                for(int it=b.cut[z];it<b.cut[z+1];it++){
                    int i=b.task[it];double v=y[i];
                    for(int j=up[i];j<int(up[i+1]);j++)v-=U[j]*x[upper[j]];
                    bad|=!isfinite(v);
                    x[i]=v;
                    if(!gather)X[q[i]]=v;
                }
                if(dep)b.gate[tid].done.store(s+1,memory_order_release);
                else {
                    #pragma omp barrier
                }
            }
            err[tid*16]=bad;
            if(gather){
                #pragma omp barrier
                #pragma omp for schedule(static) nowait
                for(int j=0;j<n;j++)X[j]=x[inv[j]];
            }
        }
        for(int t=0;t<nt;t++)require(!err[16*t],"CPU pivot or nonfinite");
    }
};
