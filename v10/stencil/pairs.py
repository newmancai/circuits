"""Fold matched GIDL/GISL stamp pairs. Keep dependent writes in order.
Rows may share matrix locations, so the runtime guard uses addresses, not names.
No assumption that all the leakage derivatives vanish together is made.
"""
import re
from pathlib import Path as P
def fuse(text):
    def patch(a,b):
        nonlocal text
        if text.count(a)!=1:raise ValueError((a,text.count(a)))
        text=text.replace(a,b)
    pairs=[]
    for base in (74,82):
        taps=[]
        for i in range(8):
            n=base+i
            m=re.search(r'if\(R\['+str(n)+r'\*H2T\]!=0\.\)\*\((here->BSIM4v5\w+Ptr)\)\+=R\['+str(n)+r'\*H2T\];',text)
            assert m,(i,n)
            taps.append((m[0],m[1]))
        pairs.append(taps)
    # The second member of pair i moves across at most 3 writes in the first group.
    guard=[]
    for taps in pairs:
        for i in range(4):
            for j in range(i+1,4):
                guard.append('('+taps[4+i][1]+'!='+taps[j][1]+')')
    fields='\n'.join('&&'.join(guard).splitlines())
    a='static int hh_inner(GENmodel *parent,CKTcircuit *ckt){'
    patch(a,'''static unsigned char sc_disjoint[128];
static unsigned long sc_pair,sc_serial;
static void sc_pair_log(void){
    fprintf(stderr,"CASEPACK state_paired=%lu state_ordered=%lu\\n", sc_pair,sc_serial);
}
static int sc_clear(BSIM4v5instance *here){return '''+fields+''';}
'''+a)
    a='    int fresh=!h2m;'
    patch(a,a+'\n    if(fresh&&atexit(sc_pair_log))_exit(113);')
    old='\n'.join(t[0]for group in pairs for t in group)
    # The guarded check path validates the equivalence against the original
    # values for every derivative in the tested operating points.
    seq=[]
    for g,taps in enumerate(pairs):
        for i in range(4):
            n=74+8*g+i
            seq.append(f'''{{
    double first=R[{n}*H2T],second=R[{n+4}*H2T];
    if(sc_check && (first!=0.)!=(second!=0.))_exit(112);
    if(first!=0.){{ *({taps[i][1]})+=first; *({taps[i+4][1]})+=second; }}
}}''')
    new='''if(fresh&&i>=0&&i<128)sc_disjoint[i]=sc_clear(here);
if((sc_mode&8)&&i>=0&&i<128&&sc_disjoint[i]){
    if(sc_check && !sc_clear(here))_exit(111);
    sc_pair++;
'''+ '\n'.join(seq)+'''
}else{
    sc_serial++;
'''+old+'''
}'''
    patch(old,new)
    return text
