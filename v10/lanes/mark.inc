extern "C" void mark_active(uniform int id,uniform int active);
static inline varying double mark_exp(varying double x,uniform int id){
 mark_active(id,(uniform int)lanemask());
 return pack_exp(x);
}
static inline varying double mark_log(varying double x,uniform int id){
 mark_active(id+8192,(uniform int)lanemask());
 return pack_log(x);
}
#define pack_exp(x) mark_exp((x),__LINE__)
#define pack_log(x) mark_log((x),__LINE__)
