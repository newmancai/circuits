/* Reuse is restricted to the initial iterate of the DC operating point.
 * Re-run the true unmodified Newton/load algorithm with bypass disabled.
 * A failed predictor terminates this process and the runner respawns it
 * without a guess, to avoid reusing partially modified device state. */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
extern double h2now(void);
static int sweep_op(CKTcircuit *c, long first, long cont, int maxiter) {
    double t=h2now();
    int n=c->CKTmaxEqNum,ns=c->CKTnumStates,mode=0;
    const char *guess=getenv("H2_GUESS"),*out=getenv("H2_PUBLISH");
    if((first & MODEUIC) || (!guess && !out))return CKTop(c,first,cont,maxiter);
    if(n<=1 || n>2000000 || ns<0)exit(97);
    int header[]={0x53575031,n,ns},got[3],rc;
    if(guess && access(guess,F_OK)==0){
        FILE *f=fopen(guess,"rb");
        if(!f||fread(got,sizeof(int),3,f)!=3||memcmp(got,header,sizeof got))exit(97);
        int i=0;
        for(CKTnode *p=c->CKTnodes->next;p;p=p->next){
            int num=0;double v;char text[4096];
            if(!fgets(text,sizeof text,f)||fread(&num,sizeof num,1,f)!=1||fread(&v,8,1,f)!=1)exit(97);
            text[strcspn(text,"\n")]=0;
            if(strcmp(text,p->name)||num!=p->number||num<=0||num>=n||!isfinite(v))exit(97);
            c->CKTrhsOld[num]=v;i++;
        }
        if(i!=n-1||fgetc(f)!=EOF||fclose(f))exit(97);
        int bp=c->CKTbypass;
        c->CKTbypass=0;
        c->CKTniState|=NISHOULDREORDER;
        c->CKTmode=cont;
        rc=NIiter(c,maxiter);
        c->CKTbypass=bp;
        if(rc!=0){fprintf(stderr,"SWEEP_RETRY code=%d\n",rc);exit(97);}
        mode=1;
    }else rc=CKTop(c,first,cont,maxiter);
    if(!rc&&out){
        char tmp[4096];if(snprintf(tmp,sizeof(tmp),"%s.part.%ld",out,(long)getpid())>=(int)sizeof(tmp))exit(98);
        FILE *f=fopen(tmp,"wbx");if(!f)exit(98);
        fwrite(header,sizeof(int),3,f);
        int i=0;
        for(CKTnode *p=c->CKTnodes->next;p;p=p->next){
            int num=p->number;
            if(num<=0||num>=n||!isfinite(c->CKTrhsOld[num]))exit(98);
            fprintf(f,"%s\n",p->name);
            fwrite(&num,sizeof num,1,f);fwrite(c->CKTrhsOld+num,8,1,f);i++;
        }
        if(i!=n-1||ferror(f)||fclose(f)||rename(tmp,out))exit(98);
    }
    fprintf(stderr,"SWEEPOP warm=%d dc_us=%.4f equations=%d states=%d\n",mode,h2now()-t,n-1,ns);
    return rc;
}
