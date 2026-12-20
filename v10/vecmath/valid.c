#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <math.h>
#include <string.h>
extern void vmcheck(double *x,double *y,int log);
static uint64_t state=7511270503ull;
static double sample(void){
 state^=state<<13;state^=state>>7;state^=state<<17;return (state>>11)*0x1p-53;
}
int main(void){
 int bad=0,tot=0;
 for(int fn=0;fn<6;fn++){
   int count=0;
   for(int run=0;run<131072;run++){
     double x[16],y[16];
     for(int i=0;i<16;i++){
       double r=sample();
       switch(fn){
       case 0:x[i]=(r-.5)*74.;break;
       case 1:x[i]=(r-.5)*1450.;break;
       case 2:x[i]=((int)(r*200000)-100000+.5)*0x1.62e42fefa39efp-8;break;
       case 3:x[i]=ldexp(1.+r,(int)(sample()*2039)-1020);break;
       case 4:x[i]=1.+(r-.5)*.14;break;
       default:x[i]=1.+ldexp(r-.5,-(int)(sample()*60));break;
       }
     }
     vmcheck(x,y,fn>=3);
     for(int i=0;i<16;i++){
       double correct=fn>=3?log(x[i]):exp(x[i]);
       if(memcmp(&correct,&y[i],8)){
         if(count<3)printf("input %a scalar %a inline %a\n",x[i],correct,y[i]);
         count++;
       }
       tot++;
     }
   }
   printf("%d: differences %d\n",fn,count);bad+=count;
 }
 printf("MATH_CHECK values=%d bad=%d\n",tot,bad);
 return bad!=0;
}
