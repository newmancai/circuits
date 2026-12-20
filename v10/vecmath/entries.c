/* Obtain exact embedded constants from the same Arm math tables as
   compat/kernels.c. Generated table files are local build outputs only. */
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "../compat/arm/math_config.h"
static uint64_t as_bits(double v){uint64_t u;memcpy(&u,&v,8);return u;}
static void def(const char* prefix,int i,double v){
 printf("#define VM_%s%d doublebits((uniform int64)0x%016llxull)\n",prefix,i,(unsigned long long)as_bits(v));
}
static void array(const char *key,uint64_t *p){
 printf("static const uniform int64 VM_%s[128]={\n",key);
 for(int j=0;j<128;j++)printf("(uniform int64)0x%016llxull%s",(unsigned long long)p[j],j==127?"\n":",\n");
 printf("};\n");
}
int main(void){
 const struct exp_data *e=&__exp_data;const struct log_data *l=&__log_data;
 uint64_t c[128],a[128],rev[128],base[128];
 for(int i=0;i<128;i++){
  c[i]=e->tab[2*i];a[i]=e->tab[2*i+1];rev[i]=as_bits(l->tab[i].invc);base[i]=as_bits(l->tab[i].logc);
 }
 array("tail",c);array("anchor",a);array("inv",rev);array("base",base);
 def("E",0,e->invln2N);def("E",1,e->shift);def("E",2,e->negln2hiN);def("E",3,e->negln2loN);
 for(int i=0;i<4;i++)def("EX",i,e->poly[i]);
 def("L",0,l->ln2hi);def("L",1,l->ln2lo);
 def("L",2,1.-0x1p-4);def("L",3,1.+0x1.09p-4);
 def("L",4,0x1p-1022);
 for(int i=0;i<5;i++)def("LN",i,l->poly[i]);
 for(int i=0;i<11;i++)def("SH",i,l->poly1[i]);
 return 0;
}
