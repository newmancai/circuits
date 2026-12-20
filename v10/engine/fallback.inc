        const char *reset_list[]={
            "H2_HOMOTOPY","H2_SEED","H2_POLISH","H2_STEPS","H2_GROUND",
            "H2_TRAN_TRY","H2_TRUST","H2_LIMIT","H2_PROTECT","H2_POLICY",
            "H2_HISTORY_IN","H2_HISTORY_OUT","H2_PUBLISH","H2_WATCH","H2_KF","H2_BRANCH","H2_NEWTON_GUARD",NULL};
        for(int j=0;reset_list[j];j++)unsetenv(reset_list[j]);
        if(getoption_f("H2_STRICT_RETRY",0)){
            setenv("H2_VECTOR","2",1);setenv("H2_EXACT","1",1);
            setenv("H2_SHADOW","1",1);setenv("H2_DC_MODEL","1",1);
            setenv("H2_BEGIN","2",1);
        }
