"""Lower a variable-lane BSIM transient call with one clock per lane."""
from pathlib import Path as P
import sys,re
v=P(sys.argv[1])
def edit(a,b):
 global s
 assert s.count(a)==1,(a,s.count(a))
 s=s.replace(a,b)
s=(v/'batch.ispc').read_text()
edit('export void batch8(uniform H2Mos * uniform info, uniform const double K[], uniform double D[], uniform double R[]){',
    '''export void mix8(uniform H2Mos * uniform info, uniform const int fk[], uniform const int fv[], uniform const int fw[],
       uniform const double K[], uniform double D[], uniform double R[], uniform int valid){
 if(programIndex<valid){''')
edit('uniform H2Mos cfg=*info;', 'varying H2Mos cfg=info[programIndex];\n varying int ik=fk[programIndex],iv=fv[programIndex],iw=fw[programIndex];')
for arg,ix in [('K','ik'),('D','iv'),('R','iw')]:
 edit(arg+'[(k)*8+programIndex]',arg+'[(k)*8+'+ix+']')
s+='}\n'
(v/'mix.ispc').write_text(s)
s=P('devices5/broker.cu').read_text()
edit('struct Record {',P('mix/group.inc').read_text()+'\nstruct Record {')
edit('    int tokens[MB_MAX]={};', '''    int mixed=getenv("H2_MIX")?atoi(getenv("H2_MIX")):0;
    long long tally[4]={};
    int tokens[MB_MAX]={};''')
edit('            // Single stage group,','''            if(mixed && (p.used>1||mixed==3))crossModel(base,p,mixed,tally);
            else {
            // Single stage group,''')
edit('            us[1]=(mbclock()-dispatch)*.001;', '''            tally[0]+=(long long)p.used*(p.pad/8);tally[1]+=(long long)p.used*(p.cnt[0]+p.cnt[1]);
            }
            us[1]=(mbclock()-dispatch)*.001;''')
edit('    fprintf(stderr,"worker=%d up_ms=',r'''    if(!cards)fprintf(stderr,"SIMD id=%d packs=%lld active=%lld mixed=%lld multi=%lld\n",id,tally[0],tally[1],tally[2],tally[3]);
    fprintf(stderr,"worker=%d up_ms=''')
# Two independent launch threads can overlap groups on one GPU. Every
# worker has its own cache. Traffic is counted per request and group.
edit('workers=cards?cards:opt("H2_STATIONS",8);','workers=cards?cards*opt("H2_STREAMS",1):opt("H2_STATIONS",8);')
edit('GPU(cudaSetDevice(id));','GPU(cudaSetDevice(id%cards));')
(v/'broker.cu').write_text(s)
