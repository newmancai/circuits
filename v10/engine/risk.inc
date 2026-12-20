            if(hh_trust){
                const int nominal=ckt->CKTtranMaxIter>1?ckt->CKTtranMaxIter:10;
                int slow=!converged&&hh_it>2*nominal;
                int before=converged&&hh_last*5>=4*nominal;
                int after=!converged&&hh_tail>0&&hh_it*5>=4*nominal;
                int repeat=converged&&hh_tail>0;
                int retry=slow;
                if(hh_trust==2)retry|=after;
                if(hh_trust==3)retry|=before;
                if(hh_trust==4)retry|=before||after||repeat;
                if(hh_trust==5)retry|=before&&hh_last>=nominal;
                /* A rejection is common. Two difficult Newton calls bracketing
                 * the same rejection are more informative than either alone. */
                static int stiff_entry;
                if(hh_trust>=6 && hh_trust<=13){
                    const int variant=(hh_trust-6)%4;
                    const int budget = !converged&&hh_it>nominal;
                    const int nearby = (repeat||after)&&stiff_entry;
                    retry |= nearby;
                    if(variant==1)retry |= budget;
                    if(variant==2)retry |= repeat || (after && hh_it>=nominal);
                    if(variant==3)retry |= budget || repeat || (after && hh_it>=nominal);
                    if(converged)stiff_entry=before;
                }
                if(retry){
                    fprintf(stderr,"POLICY restart time=%.15g dt=%.15g slow=%d before=%d after=%d repeat=%d\n",
                            ckt->CKTtime,ckt->CKTdelta,slow,before,after,repeat);
                    exit(97);
                }
                if(converged)hh_tail=5;
                else if(hh_tail>0)hh_tail--;
                hh_last=converged?0:hh_it;
            }
