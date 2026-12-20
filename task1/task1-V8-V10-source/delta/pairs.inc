    // Block Gauss-Jordan, two pivots per reciprocal. Reject invalid blocks.
    // Evaluate the 2x2 determinant with a compensated cross product.
    #pragma unroll
    for(int k=0;k<16;k+=2){
        double aa=__shfl_sync(FULL,a[k],k);
        double ba=__shfl_sync(FULL,a[k+1],k);
        double ab=__shfl_sync(FULL,a[k],k+1);
        double bb=__shfl_sync(FULL,a[k+1],k+1);
        double p=ab*ba;
        double det=fma(aa,bb,-p)-fma(ab,ba,-p);
        double inv=__drcp_rn(det);
        if(!(fabs(aa)>1.e-30&&fabs(det)>1.e-30*fabs(aa))||!isfinite(inv)||!isfinite(det))bad|=1<<k;
        double x=fma(bb,a[k],-ab*a[k+1])*inv;
        double y=fma(aa,a[k+1],-ba*a[k])*inv;
        #pragma unroll
        for(int j=0;j<16;j++)if(j!=k&&j!=k+1){
            double u=__shfl_sync(FULL,a[j],k);
            double v=__shfl_sync(FULL,a[j],k+1);
            a[j]=fma(-v,y,fma(-u,x,a[j]));
        }
        a[k]=x;a[k+1]=y;
    }
