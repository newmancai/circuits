/* Bind a verified affine/rational Datasweep to the native device fields
 * before CKTsetup and CKTtemp. Each worker owns a copy-on-write snapshot. */
#include "ngspice/cktdefs.h"
#include "spicelib/devices/bsim4v5/bsim4v5def.h"
#include "spicelib/devices/cap/capdefs.h"
#include "spicelib/devices/isrc/isrcdefs.h"
#include <stdint.h>
#include <sys/stat.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
typedef struct {int kind,number;const char* name;double *dst[9];double *mirror;int ext;} FBind;
static FBind binds[128];
static int nb;
static void fc(int b,const char *msg){if(!b){fprintf(stderr,"BINDING error %s\n",msg);fflush(stderr);exit(117);}}
static void collect_f(CKTcircuit *c){
    int count[4]={0};
    fc(c!=NULL,"no circuit");
    for(int k=0;k<DEVmaxnum;k++)if(c->CKThead[k]&&DEVices[k]){
        const char *type=DEVices[k]->DEVpublic.name;
        int id=!strcmp(type,"BSIM4v5")?1:!strcmp(type,"Capacitor")?2:!strcmp(type,"Isource")?3:0;
        if(!id)continue;
        for(GENmodel *m=c->CKThead[k];m;m=m->GENnextModel)
        for(GENinstance *e=m->GENinstances;e;e=e->GENnextInstance){
            fc(nb<128,"capacity");
            FBind *b=&binds[nb++];b->kind=id;b->number=++count[id];b->name=e->GENname;
            if(id==1){
                BSIM4v5instance *q=(BSIM4v5instance*)e;
                b->dst[0]=&q->BSIM4v5l;b->dst[1]=&q->BSIM4v5w;
                b->dst[2]=&q->BSIM4v5m;
                b->dst[3]=&q->BSIM4v5sourceArea;b->dst[4]=&q->BSIM4v5drainArea;
                b->dst[5]=&q->BSIM4v5sourcePerimeter;b->dst[6]=&q->BSIM4v5drainPerimeter;
                b->dst[7]=&q->BSIM4v5sourceSquares;b->dst[8]=&q->BSIM4v5drainSquares;
                b->ext=q->BSIM4v5sourceAreaGiven;
                fc(q->BSIM4v5lGiven&&q->BSIM4v5wGiven&&q->BSIM4v5mGiven,"WLm explicit");
                fc(b->ext==!!q->BSIM4v5drainAreaGiven&&b->ext==!!q->BSIM4v5sourcePerimeterGiven&&
                   b->ext==!!q->BSIM4v5drainPerimeterGiven&&b->ext==!!q->BSIM4v5sourceSquaresGiven&&
                   b->ext==!!q->BSIM4v5drainSquaresGiven,"geometry");
            }else if(id==2){
                CAPinstance *q=(CAPinstance*)e;
                b->dst[0]=&q->CAPcapac;b->mirror=&q->CAPcapacinst;
                fc(q->CAPcapGiven&&q->CAPcapac==q->CAPcapacinst,"capacitor initial value");
            }
            else b->dst[0]=&((ISRCinstance*)e)->ISRCdcValue;
        }
    }
    fc(count[1]==46&&count[2]==3&&count[3]==1,"device count");
}
static void dump_f(const char *where){
    FILE *f=fopen(where,"wx");fc(f!=NULL,"diagnostic output");
    for(int i=0;i<nb;i++){
        FBind *b=&binds[i];
        if(b->mirror)fc(*b->dst[0]==*b->mirror,"capacitor mirror");
        fprintf(f,"%d\t%d\t%s\t%d",b->kind,b->number,b->name,b->ext);
        for(int j=0;j<9&&b->dst[j];j++)fprintf(f,"\t%.17g",*b->dst[j]);
        fputs("\n",f);
    }
    fc(!fclose(f),"diagnostic flush");
}
/*MASTER*/
static void snapshot_f(CKTcircuit *c){
    char *dump=getenv("H2_BIND_OUT"),*file=getenv("H2_BIND_IN");
    if(!dump&&!file)return;
    collect_f(c);
    if(dump){dump_f(dump);fflush(NULL);_exit(0);}
    /*ENTER*/
}
