/* Diagnostic only. Check for bit-identical (X,state,mode) recurrences
   within a single Newton call. This does not authorize skipping any step. */
#include <stdint.h>
#include <string.h>
#include <math.h>
static int hstudy=-1;
static void hprobe(CKTcircuit *c,int it,int ip){
    if(hstudy<0)hstudy=getenv("H2_PATH_TRACE")?atoi(getenv("H2_PATH_TRACE")):0;
    if(!hstudy||h2tran||!c->CKTkluMODE||it>103)return;
    int n=0;
    for(CKTnode *v=c->CKTnodes;v;v=v->next)if(v->number>n)n=v->number;
    int w=c->CKTnumStates;
    if(n>255||w>2048)return;
    static double x[104][256],h[104][2048];
    static long mode[104];static int state[104],pass[104],call;
    if(!it)call++;
    mode[it]=c->CKTmode;pass[it]=ip;state[it]=c->CKTniState;
    memcpy(x[it],c->CKTrhsOld,sizeof(double)*(n+1));
    memcpy(h[it],c->CKTstate0,sizeof(double)*w);
    int repeat=0,sw=0,modeeq=0,best=0;
    double d1=0,d2=0,nearest=INFINITY;
    for(int j=it-1;j>=0;j--){
        double diff=0;
        if(it-j<=8)for(int k=1;k<=n;k++){
            double z=fabs(x[it][k]-x[j][k]);
            if(z>diff)diff=z;
        }
        if(it-j==1)d1=diff;
        if(it-j==2)d2=diff;
        if(it-j<=8&&diff<nearest){nearest=diff;best=it-j;}
        if(memcmp(x[it],x[j],8*(n+1)))continue;
        if(!repeat)repeat=it-j;
        if(memcmp(h[it],h[j],8*w))continue;
        if(!sw)sw=it-j;
        if(mode[j]==mode[it]&&state[j]==state[it]&&pass[j]==pass[it]){modeeq=it-j;break;}
    }
    fprintf(stderr,"NEWTON %d %d %.17g %.17g %ld %d %d %d %.9g %.9g %d %.9g\n",
        call,it,c->CKTdiagGmin,c->CKTgmin,mode[it],repeat,sw,modeeq,d1,d2,best,nearest);
}
