from pathlib import Path as P
import json,sys
d=P(sys.argv[1]);mode=sys.argv[2]
def patch(a,b):
 with (d/'prune.py').open('a')as f:f.write('\nupd('+repr(a)+','+repr(b)+')\n')
if mode=='trace':
 for name in ('dc','batch'):
  p=d/(name+'.ispc')
  src=p.read_text();i=src.index('struct H2Mos')
  p.write_text(src[:i]+P('lanes/mark.inc').read_text()+'\n'+src[i:])
 patch('static int h2seq,',P('lanes/observe.inc').read_text()+'\nstatic int h2seq,')
 old='''        for(int i=0;i<h->padded;i+=H2T)
            (hh_strict?(dc?exactDC:exactTR):(dc?batchDC:batch8))(h,fixed+i*H2P,values+i*H2IN,stamps+i*H2OUT);'''
 patch(old,old.replace('i+=H2T)','i+=H2T){lbase=i;')+'\n        }\n        mark_finish(dc,h->count);')
else:
 sets=json.loads(P('lanes/choices.json').read_text())
 src='''    if(count==46){
        const char *key=getenv("H2_LANES");
        if(key){'''
 for key,seq in sets.items():
  assert key.isalnum()and sorted(seq)==list(range(46))
  rev=[seq.index(i)for i in range(46)]
  src+='if(!strcmp(key,"'+key+'")){static const int map[46]={'+','.join(str(k)for k in rev)+'};memcpy(h2ix,map,sizeof map);}\n'
 src+='        }\n    }\n'
 line='    for(int i=0;i<count;i++)h2ix[i]=i;'
 patch(line,line+'\n'+src)
