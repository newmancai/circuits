#include <sys/file.h>
#include "protocol.h"
#include "copies.inc"
static struct {
 int init,active,gpu,n,cls[MAXROWS],classes,process,shared;
 long long eval,hits,other,calls,conflict,voltage,packed;
 double wait,temp;
 VShared *shared_data;
 VSlot *slot;
 VEntry *table;
} vstate;
static void vreport(void) {
 FILE *f=fopen("metrics","w"); if (!f) return;
 fprintf(f,"%d %d %d %lld %lld %lld %lld %lld %lld %.9f %lld\n",
 vstate.active,vstate.n,vstate.classes,vstate.calls,vstate.eval,vstate.hits,
 vstate.other,vstate.conflict,vstate.voltage,vstate.wait,vstate.packed);
 fclose(f);
}
static int vinit(GENmodel *inModel,CKTcircuit *ckt) {
 vstate.init=1;
 const char *mode=getenv("V11_MODE");
 if (!mode || !getenv("V11_PATH")) return 0;
 vstate.gpu=!strcmp(mode,"gpu");
 vstate.shared=!strcmp(mode,"shared");
 if (!vstate.gpu && !vstate.shared && strcmp(mode,"local")) return 0;
 vstate.process=getpid();
 vstate.temp=ckt->CKTtemp;
 int slot=atoi(getenv("V11_LANE"));
 if(slot<0 || slot>=MAXLANES) return 0;
 int fd=open(getenv("V11_PATH"),O_RDWR); if(fd<0)abort();
 if(flock(fd,LOCK_EX)) abort();
 VShared *s=vstate.shared_data=vmap(fd);
 vstate.slot=&s->slot[slot];
 vstate.table=(vstate.shared ? s->cache : vstate.gpu ? NULL : (VEntry *)calloc(VNCACHE,sizeof(VEntry)));
 int seen[MAXCLASS]={0}, n=0, ok=1;
 for (BSIM4v7model *model=(BSIM4v7model*)inModel;model;model=BSIM4v7nextModel(model)) {
    if (model->BSIM4v7rdsMod || model->BSIM4v7tnoiMod || model->BSIM4v7igcMod!=1 ||
        model->BSIM4v7igbMod!=1 || model->BSIM4v7capMod!=2 || model->BSIM4v7mobMod!=0) {ok=0;break;}
    for(BSIM4v7instance *here=BSIM4v7instances(model); here;here=BSIM4v7nextInstance(here)) {
        if (here->BSIM4v7rgateMod!=1 || here->BSIM4v7trnqsMod || here->BSIM4v7acnqsMod || n==MAXROWS) {ok=0;break;}
        VClass p;
        vpack(&p,model,here,ckt);
        int id=0;
        for (;id<s->count;id++) if(!memcmp(&s->classes[id],&p,sizeof(p)))break;
        if(id==MAXCLASS){ok=0;break;}
        if(id==s->count){s->classes[id]=p;vwrite(&s->count,id+1);}
        if (!seen[id]++) ++vstate.classes;
        vstate.cls[n++]=id;
    }
    if (!ok) break;
 }
 vstate.n=n;
 FILE *f=fopen("classes","w");
 if (f) {for(int j=0;j<MAXCLASS;j++) if(seen[j])fprintf(f,"%d %d\n",j,seen[j]); fclose(f);}
 flock(fd,LOCK_UN);close(fd);
 atexit(vreport);
 return vstate.active=ok;
}
static int vstart(GENmodel *m,CKTcircuit *c) {
 if(!vstate.init) vinit(m,c);
 if(!vstate.active || c->CKTtemp!=vstate.temp) return 0;
 ++vstate.calls;
 vstate.voltage+=vstate.n;
 return 1;
}
static inline uint64_t vbits(double x) {
 uint64_t u;memcpy(&u,&x,8);return u;
}
static inline VAnswer *vlookup(const VKey *k,VEntry **miss) {
 uint64_t v=(vbits(k->ds)*0x9e3779b97f4a7c15ULL) ^ (vbits(k->gs)*0x94d049bb133111ebULL)
          ^ (vbits(k->bs)*0xbf58476d1ce4e5b9ULL) ^ ((k->id*2ULL+k->cv)*0x517cc1b727220a95ULL);
 v^=v>>32;v^=v>>16;
 VEntry *e=vstate.table+(v&(VNCACHE-1));
 *miss=NULL;
 if (vstate.shared && __atomic_exchange_n(&e->lock,1,__ATOMIC_ACQUIRE)){
    ++vstate.conflict;return NULL;
 }
 if(e->owner && !memcmp(&e->key,k,sizeof(VKey))){
    ++vstate.hits;
    if(!vstate.shared)return &e->answer;
    if(e->owner!=vstate.process)++vstate.other;
    static VAnswer copy;
    copy=e->answer;
    vwrite(&e->lock,0);
    return &copy;
 }
 *miss=e; return NULL;
}
static inline void vstore(VEntry *e,VKey k) {
 e->key=k;e->owner=vstate.process;
 if(vstate.shared)vwrite(&e->lock,0);
}
static inline void vdispatch(int n) {
 VSlot *s=vstate.slot;
 s->n=n;
 if(!n)return;
 vstate.packed+=n;
 double start=vnow();
 vwrite(&s->state,1);
 __atomic_fetch_add(&vstate.shared_data->work,1,__ATOMIC_RELEASE);
 vsignal(&vstate.shared_data->work);
 while(vread(&s->state)!=0) {
    vwait(&s->state,1);
    if(vnow()-start>15)abort();
 }
 vstate.wait+=vnow()-start;
}
