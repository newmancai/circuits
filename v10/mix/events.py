"""Separate CPU timeline build. Run output includes the cost of logging."""
from pathlib import Path as P
import sys
root=P(sys.argv[1])/'ngspice-47/src'
p=root/'maths/ni/niiter.c';base=p.with_name('tracks-base.c')
if not base.exists():base.write_bytes(p.read_bytes())
s=base.read_bytes().decode('latin1')
def edit(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a));s=s.replace(a,b)
edit('double h2now(void){',r'''
typedef struct {double start,stop;int kind,token;} HTime;
static HTime live_clock[16384];
static int live_count,live_case,live_trace=-1;
static void trace_flush(void){
    if(!live_case||!live_count)return;
    char f[128];snprintf(f,sizeof f,"test_%03d.cpu",live_case);
    FILE *fp=fopen(f,"wbx");
    if(!fp||fwrite(live_clock,sizeof(HTime),live_count,fp)!=(size_t)live_count||fclose(fp))_exit(93);
}
void trace_cpu(int kind,double start,double end){
    if(live_trace<0){
        live_trace=getenv("H2_SPANS")&&atoi(getenv("H2_SPANS"));
        if(live_trace&&getenv("H2_CASE"))live_case=atoi(getenv("H2_CASE"));
        if(live_case&&atexit(trace_flush)!=0)_exit(93);
    }
    if(!live_trace||!live_case)return;
    if(live_count==16384||!(end>=start))_exit(93);
    live_clock[live_count++]=(HTime){start,end,kind,live_case};
}
double h2now(void){''')
edit('h2facus+=h2now()-h2t;', '{double t=h2now();trace_cpu(3,h2t,t);h2facus+=t-h2t;}')
edit('h2solveus+=h2now()-h2t;', '{double t=h2now();trace_cpu(4,h2t,t);h2solveus+=t-h2t;}')
p.write_bytes(s.encode('latin1'))
v=P(sys.argv[2])
f=v/'remote.py';s=P('devices5/remote.py').read_text()
s+=r'''
model='extern void trace_cpu(int,double,double);\n'+model
for left,right in [('h2packus+=t1-t0;', 'trace_cpu(1,t0,t1);h2packus+=t1-t0;'),('h2commitus+=h2now()-t2;','{double stop=h2now();trace_cpu(2,t2,stop);h2commitus+=stop-t2;}')]:
 assert model.count(left)==1
 model=model.replace(left,right)
'''
f.write_text(s)
