/* Offline opportunity study only. Reject the cycle hypothesis unless the
   two solution vectors and the entire assembled systems match byte-for-byte.
   The two hashes of the device state are a further necessary filter, never
   an authorization to skip a Newton step. */
#include "wire2.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <vector>
template<class T>static T readItem(FILE *f){T v;assert(fread(&v,sizeof(v),1,f)==1);return v;}
int main(int argc,char**argv){
    if(argc!=2)return 2;
    puts("file,mode,seq,n,x_same,possible_cycle,period,remaining,first_repeat");
    for(auto const &p:std::filesystem::directory_iterator(argv[1])){
        if(p.path().extension()!=".bin")continue;
        FILE *f=fopen(p.path().c_str(),"rb");
        assert(f&&readItem<int>(f)==NS_MAGIC);
        readItem<NsLayout>(f);
        int tag=readItem<int>(f);
        while(tag==NS_START){
            NsState state=readItem<NsState>(f);
            std::vector<NsCheck> ref;
            while((tag=readItem<int>(f))==NS_REF)ref.emplace_back(readItem<NsCheck>(f));
            int n=(int)ref.size(),x=0,m=0,period=0,left=0,first=0;
            for(int i=0;i<n;i++){
                for(int j=i-1;j>=0;j--){
                    auto &a=ref[i],&b=ref[j];
                    if(memcmp(a.x,b.x,sizeof(a.x)))continue;
                    x++;
                    if(a.hd==b.hd&&a.hr==b.hr&&a.noncon==b.noncon&&a.special&&b.special&&
                       !memcmp(a.raw,b.raw,sizeof(a.raw))){
                        m++;
                        if(!period){
                            first=i+1;period=i-j;
                            left=(n-i-1)/period*period;
                        }
                        break;
                    }
                }
            }
            printf("%s,%d,%d,%d,%d,%d,%d,%d,%d\n",p.path().filename().c_str(),state.h.CKTmode,
                   state.seq,n,x,m,period,left,first);
        }
        assert(tag==NS_END&&fgetc(f)==EOF);fclose(f);
    }
}
