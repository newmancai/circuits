def replace(a,b):
 global model
 assert model.count(a)==1,(a,model.count(a))
 model=model.replace(a,b)
replace('/*PREAMBLE*/',P('devices5/mbclient.inc').read_text())
replace('/*CONNECT*/','if(!mbconnect(parent))return 0;')
replace('h->bad=1;/*SUBMIT*/','mbpublish(h);')
(t/'multibox.h').write_bytes(P('devices5/multibox.h').read_bytes())
