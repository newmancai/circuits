#pragma once
#include "prediction.h"
#include "contract.h"
// This extension is evaluated separately. Never consults x, b, filename or GPU timing.
static void choose(int n,const int *r,const int *j,const double *a,HybridPattern&base,
                   int &tail,int threshold,bool frozen,double tol){
    const int mode=tune("PLANS",1);
    if(mode==1&&base.prefix<n&&base.swapped*100LL>base.prefix&&base.work<100000000LL){
        printf("caution prefix=%d swaps=%d\n",base.prefix,base.swapped);
        return;
    }
    if(!mode||n<512||n>410000||base.l.size()+base.u.size()>18500000)return;
    // Keep high-arithmetic-intensity large fronts on the primary algorithm.
#ifdef NO_CKTSO
    if(mode==1&&n>=80000&&(base.work>200000000LL||(!frozen&&base.work>35000000LL)))return;
#else
    if(mode==1&&n>=80000&&(base.work>200000000LL||!frozen))return;
#endif
    double t=now();
    Prediction initial;
    if(!initial.evaluate(base,tail,threshold))return;
    initial.print(0,tail);
    bool small=n<16000&&r[n]<64LL*n;
    if(mode==1&&initial.depth<(small?18:40)&&base.work<50000000LL)return;
    int id=0,outTail=tail;
    Prediction best=initial;
    HybridPattern selected;
    vector<int> cuts={0}; if(!small)cuts.push_back(1024);
    if(tail&&tail!=1024)cuts.push_back(tail);
    auto consider=[&](int k,HybridPattern &z,bool allowPath){
        // Reject excessive extra fill, work or scatter even if depth is attractive.
        if(z.l.size()+z.u.size()>size_t(initial.slots*2.25+100000)||z.work>initial.work*6LL+80000000LL)return;
        Prediction local;int localTail=0;
        for(int cut:cuts){
            Prediction p;
            if(!p.evaluate(z,cut,threshold))continue;
            p.print(k,cut);
            bool rejects=p.target>initial.target*3LL+6000000||p.padded>initial.padded*6LL+180000000;
#ifdef NO_CKTSO
            if(rejects&&initial.depth>=320&&3*p.depth<=initial.depth&&p.time<initial.time*.60&&
               p.target<=220000000&&p.padded<=1800000000&&p.slots<=initial.slots*2)rejects=false;
            if(rejects&&initial.depth>=160&&2*p.depth<=initial.depth&&p.time<initial.time*.65&&
               p.target<=110000000&&p.padded<=800000000&&p.slots<=initial.slots*2)rejects=false;
#endif
            if(rejects)continue;
            if(p.time<local.time){local=p;localTail=cut;}
        }
        if(k!=0&&local.time<best.time){
            selected=z;best=local;id=k;outTail=localTail;
        }else if(k==0&&local.time<best.time){
            best=local;id=0;outTail=localTail;
        }
        if(!allowPath||local.depth<(small?22:40)||local.slots>6000000)return;
        auto ord=paths(z,threshold,2);
        auto along=relocate(z,ord);
        Prediction p;
        if(!p.evaluate(along,localTail,threshold))return;
        p.print(k+10,localTail);
        if(p.time<best.time&&p.target<=initial.target*2LL+2000000&&p.padded<=initial.padded*3LL+120000000){
            selected=move(along);best=p;id=k+10;outTail=localTail;
        }
    };
    consider(0,base,true);
    // When arithmetic is negligible, fewer dependent levels can justify modest fill.
    bool latency=initial.work<5000000LL&&initial.depth>=48&&initial.slots<1000000;
    const bool search=small||mode>1||latency||initial.depth>=78||(n<25000&&initial.depth>=40);
    if(search){
        WeightedMatching wm;vector<int> match;
        if(wm.solve(n,r,j,a,match,true)){
            const char* options[]={"red","metis","amd","sccnd"};
            // Portfolio on the same nonzero maximum-product transversal.
            for(int k=0;k<(small?4:2);k++){
                HybridPattern z;DirectedOrdering g;
                g.make(n,r,j,match,options[k],100,3,z.p,z.q,0,threshold,false);
                if(!z.checked(n,r,j,a,small?160000000LL:25000000LL,tol,min(19000000,int(initial.slots*2.25+100000))))continue;
                if(z.prefix<n&&z.swapped*200LL>z.prefix&&z.work<120000000LL&&tune("CAREFUL",1)){
                    HybridPattern full;
                    full.p=z.p;full.q=z.q;
                    if(!full.checked(n,r,j,a,450000000LL,tol,min(19000000,int(initial.slots*2.25+100000)))||full.prefix<n)continue;
                    printf("rechecked id=%d prefix=%d prior=%d swaps=%d\n",k+1,full.prefix,z.prefix,full.swapped);
                    z=move(full);
                }
                consider(k+1,z,true);
            }
        }
    }
    // Require a margin because a critical path estimate does not account for IR.
    if(best.time<.9*initial.time||mode==3){
        if(id)base=move(selected);
        tail=outTail;
    }else{id=0;best=initial;}
    printf("chosen id=%d tail=%d nz=%lld depth=%d score=%.3f basetime=%.3f elapsed=%.6f\n",
           id,tail,best.slots,best.depth,best.time,initial.time,now()-t);
}
