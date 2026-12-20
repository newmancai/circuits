/* Transfer of *curvature* between accepted trajectories. Only the proposed
   first iterate changes. Rejected steps never modify the shared trajectory. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <math.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
static size_t historyStride;
static int historyRows,historyN,historyCalls,historyFound,historyHit;
static const char *historyOut,*historyIn;
static double historyAmount;
static double *historyOwned;
static const double *historyShared;
double sweepOffset[4096];
int sweepGuide;
static void historyClose(void){
    fprintf(stderr,"CROSS visited=%d available=%d accepted_pred=%d recorded=%d\n",historyCalls,historyFound,historyHit,historyRows);
    if(!historyOut || historyRows<3)return;
    char s[4096];if(snprintf(s,sizeof s,"%s.part.%ld",historyOut,(long)getpid())>=(int)sizeof s)return;
    FILE *f=fopen(s,"wbx");if(!f)return;
    int head[]={0x47554944,historyN,historyRows,0};
    fwrite(head,4,4,f);fwrite(historyOwned,8,historyRows*historyStride,f);
    if(!ferror(f)&&fclose(f)==0)rename(s,historyOut);
}
static void historyAccepted(CKTcircuit *c){
    if(!historyN){
        historyN=c->CKTnumStates;historyStride=historyN+1;
        historyOut=getenv("H2_HISTORY_OUT");historyIn=getenv("H2_HISTORY_IN");
        if(historyN<=0||historyN>4096){historyIn=historyOut=NULL;return;}
        if(!historyOut&&!historyIn)return;
        atexit(historyClose);
        if(historyOut){historyOwned=malloc(1024*8*historyStride);if(!historyOwned)historyOut=NULL;}
        if(historyIn){
            historyAmount=getenv("H2_TRANSFER")?atof(getenv("H2_TRANSFER")):1.;
            int fd=open(historyIn,O_RDONLY|O_NOFOLLOW);if(fd<0)return;
            int h[4];struct stat st;
            if(read(fd,h,16)==16&&h[0]==0x47554944&&h[1]==historyN&&h[2]>=3&&h[2]<=1024
                &&!fstat(fd,&st)&&st.st_size==16+8*(off_t)h[2]*historyStride){
                void *p=mmap(NULL,st.st_size,PROT_READ,MAP_PRIVATE,fd,0);
                if(p!=MAP_FAILED){historyShared=(double*)p+2;historyRows=h[2];}
            }
            close(fd);
        }
    }
    if(!historyOut||historyRows>=1024||!c->CKTstate0)return;
    double *v=historyOwned+historyRows*historyStride;
    if(historyRows&&c->CKTtime<=v[-(int)historyStride])return;
    *v=c->CKTtime;memcpy(v+1,c->CKTstate0,historyN*8);historyRows++;
}
static const double *bracketTime(double t,double *frac){
    int low=0,high=historyRows-1;
    while(high-low>1){
        int k=(low+high)/2;
        if(historyShared[k*historyStride]>t)high=k;
        else low=k;
    }
    const double *left=historyShared+low*historyStride;
    *frac=fmin(1.,fmax(0.,(t-*left)/(left[historyStride]-*left)));
    return left+1;
}
static void historyPropose(CKTcircuit *c){
    sweepGuide=0;historyCalls++;
    if(!historyShared||!(c->CKTmode&MODEINITPRED)||c->CKTnumStates!=historyN)return;
    double dt=c->CKTdelta,prev=c->CKTdeltaOld[1],t=c->CKTtime;
    if(dt<=0||prev<=0||t<dt+prev||dt>3.5*prev||t>historyShared[(historyRows-1)*historyStride]+1.e-16)return;
    double alpha,beta,gamma;
    const double *a=bracketTime(t,&alpha),*b=bracketTime(t-dt,&beta),*h=bracketTime(t-dt-prev,&gamma);
    historyFound++;
    if(a==b&&b==h)return;
    double ratio=dt/prev;
    for(int i=0;i<historyN;i++){
        double va=a[i]+alpha*(a[i+historyStride]-a[i]);
        double vb=b[i]+beta*(b[i+historyStride]-b[i]);
        double vh=h[i]+gamma*(h[i+historyStride]-h[i]);
        double correction=historyAmount*((va-vb)-ratio*(vb-vh));
        sweepOffset[i]=fmin(.05,fmax(-.05,correction));
    }
    sweepGuide=1;historyHit++;
}
