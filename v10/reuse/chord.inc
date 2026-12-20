/* Candidate numeric reuse. A fresh ngspice load supplies every Jacobian.
 * Never accept a stale factor by step index. Check the original equations
 * component by component; a miss is refactored by vanilla KLU. */
static int chordMode,chordInit,chordN,chordNz,chordKept,chordSaved;
static int chordExact,chordTrials,chordMiss,chordCalls,chordDiff,chordColumns;
static double *chordA,*chordX,*chordR,*chordAbs,chordWorst,chordUse;
static FILE *chordTrace;
long long sweepMosCalls,sweepMosBypassed,sweepMosPred;
static void finishChord(void){
    fprintf(stderr,"NUMERIC eligible=%d tried=%d hits=%d exact=%d misses=%d worst=%.7g spent_us=%.3f changes=%d columns=%d mos=%lld bypasses=%lld predictions=%lld\n",
        chordCalls,chordTrials,chordKept,chordExact,chordMiss,chordWorst,chordUse,chordDiff,chordColumns,sweepMosCalls,sweepMosBypassed,sweepMosPred);
    if(chordTrace)fclose(chordTrace);
}
static int tryChord(CKTcircuit *c,int reordered){
    if(!chordInit){
        chordInit=1;chordMode=getenv("H2_CHORD")?atoi(getenv("H2_CHORD")):0;
        if(getenv("H2_CSC"))chordTrace=fopen(getenv("H2_CSC"),"wb");
        atexit(finishChord);
    }
    if(!chordMode&&!chordTrace)return 0;
    if(!c->CKTkluMODE||c->CKTdiagGmin!=0.){chordSaved=0;return 0;}
    KLUmatrix *s=c->CKTmatrix->SMPkluMatrix;
    if(!s||s->KLUmatrixIsComplex||!s->KLUmatrixAx){chordSaved=0;return 0;}
    int n=(int)s->KLUmatrixN,nz=s->KLUmatrixAp[n];
    double *a=s->KLUmatrixAx,*b=c->CKTrhs+1;
    if(!chordA){
        chordN=n;chordNz=nz;chordA=malloc((size_t)(nz+3*n)*8);
        if(!chordA)exit(109);
        chordX=chordA+nz;chordR=chordX+n;chordAbs=chordR+n;
        for(int i=1;i<=n;i++)if(s->KLUmatrixNodeCollapsingNewToOld[i]!=(unsigned)i)exit(110);
        if(chordTrace){
            int sizes[]={n,nz};
            fwrite(sizes,4,2,chordTrace);fwrite(s->KLUmatrixAp,4,n+1,chordTrace);fwrite(s->KLUmatrixAi,4,nz,chordTrace);
        }
    }
    if(n!=chordN||nz!=chordNz)exit(111);
    if(chordTrace){
        double fields[]={c->CKTtime,c->CKTdelta,h2steps,h2solves,reordered};
        fwrite(fields,8,5,chordTrace);fwrite(a,8,nz,chordTrace);fwrite(b,8,n,chordTrace);
    }
    if(reordered||!chordMode){chordSaved=0;return 0;}
    chordCalls++;
    if(chordSaved&&s->KLUmatrixNumeric&&s->KLUmatrixSymbolic){
        int exact=memcmp(chordA,a,nz*8)==0;
        int evaluate=exact||chordMode==2||chordMode==4;
        if(!exact&&chordMode>=3){
            int changes=0,cols=0;
            for(int i=0;i<n;i++){
                int different=0;for(int h=s->KLUmatrixAp[i];h<s->KLUmatrixAp[i+1];h++)different+=(chordA[h]!=a[h]);
                changes+=different;cols+=(different!=0);
            }
            chordDiff+=changes;chordColumns+=cols;
            if(chordMode==3)evaluate=(cols<=n/8);
        }
        if(evaluate){
            chordTrials++;double start=h2now();
            memcpy(chordX,b,n*8);
            int ok=klu_solve(s->KLUmatrixSymbolic,s->KLUmatrixNumeric,n,1,chordX,s->KLUmatrixCommon);
            double worst=0.;
            if(ok){
                for(int i=0;i<n;i++){chordR[i]=-b[i];chordAbs[i]=fabs(b[i]);}
                for(int i=0;i<n;i++){
                    double x=chordX[i];
                    if(!isfinite(x)){ok=0;break;}
                    for(int h=s->KLUmatrixAp[i];h<s->KLUmatrixAp[i+1];h++){
                        int j=s->KLUmatrixAi[h];double y=a[h]*x;
                        chordR[j]+=y;chordAbs[j]+=fabs(y);
                    }
                }
                for(int i=0;i<n&&ok;i++){
                    double y=fabs(chordR[i]),den=chordAbs[i]+1.e-12;
                    if(!isfinite(y)||!isfinite(den)||y>den*5.e-13)ok=0;
                    else worst=fmax(worst,y/den);
                }
            }
            chordUse+=h2now()-start;
            if(ok){
                chordWorst=fmax(chordWorst,worst);chordKept++;chordExact+=exact;
                memcpy(b,chordX,n*8);return 1;
            }
            chordMiss++;
        }
    }
    memcpy(chordA,a,nz*8);chordSaved=1;
    return 0;
}
