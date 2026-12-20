# Included by frontend.py in a generated, transient-only executable.
def cut(a,b,repl):
 global model
 i=model.index(a);j=model.index(b,i);model=model[:i]+repl+model[j:]
for index in [0,1]:
 key='for(int j=0;j<H2S;j++){'
 if index==0:
  # Reload nonlinear state and integration history. No S2 access outside
  # predictor mode and no S1 voltage access in a floating iteration.
  cut(key,'\n        }\n    }\n    if(at!=',r'''for(int j=0;j<11;j++)D[(H2M+j)*8]=ckt->CKTstate0[start+j];
            D[(H2M+27)*8]=ckt->CKTstate0[start+27];
            for(int j=11;j<=16;j++)D[(H2M+H2S+j)*8]=ckt->CKTstate1[start+j];
            if(h->CKTmode&(MODEINITPRED|MODEINITTRAN)){
                for(int j=0;j<11;j++)D[(H2M+H2S+j)*8]=ckt->CKTstate1[start+j];
                D[(H2M+H2S+27)*8]=ckt->CKTstate1[start+27];
                if(h->CKTmode&MODEINITPRED){
                    for(int j=0;j<11;j++)D[(H2M+2*H2S+j)*8]=ckt->CKTstate2[start+j];
                    D[(H2M+2*H2S+27)*8]=ckt->CKTstate2[start+27];
                }
            }''')
 else:
  cut(key,'            ckt->CKTnoncon',r'''for(int j=0;j<=16;j++)ckt->CKTstate0[start+j]=D[(H2M+j)*8];
            ckt->CKTstate0[start+19]=D[(H2M+19)*8];
            ckt->CKTstate0[start+21]=D[(H2M+21)*8];
            ckt->CKTstate0[start+27]=D[(H2M+27)*8];
            ckt->CKTstate0[start+28]=D[(H2M+28)*8];
            if(h->CKTmode&MODEINITTRAN)
                for(int j=11;j<=16;j++)ckt->CKTstate1[start+j]=D[(H2M+H2S+j)*8];
''')
model=model.replace('||!ckt->CKTstate1)return 0;', '||!ckt->CKTstate1||((ckt->CKTmode&MODEINITPRED)&&!ckt->CKTstate2)){h2use=0;return 0;}')
