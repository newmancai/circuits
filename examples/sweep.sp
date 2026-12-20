RC charging curves at three resistance values
.param resistance=1000
Vdrive in 0 DC 1
R1 in out {resistance}
C1 out 0 1p ic=0
.tran 10p 8n uic sweep data=loads
.data loads
resistance
500
1000
2000
.enddata
.print tran v(out)
.end
