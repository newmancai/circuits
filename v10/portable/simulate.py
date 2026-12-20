"""Single strict Public100 run. No reference waveform or baseline is opened."""
import os,sys,math
from pathlib import Path as P
from compare100 import variants,fast,h
def main(d,v,mode):
 if mode not in ('kf','strict','snapshot'):raise ValueError('Use kf, strict or snapshot.')
 if mode=='snapshot' and 'void hh_checkpoint(void)' not in P(v,'fork.inc').read_text():
  raise ValueError('Use WITH_SNAPSHOT=1 when building and NG_ENGINE=cohort1 when running.')
 n=len(os.sched_getaffinity(0))
 assert n==16 and not P(d).exists()
 fast.patch()
 metrics=h.batch(P(d),n=100,clients=n,**variants(v,n)[mode])
 w=metrics['runs']
 if mode=='snapshot':
  print('DC checkpoint individually integrated',sum(q.get('share_clone',0)for q in w),'cold fallback',sum(q.get('share_cold',0)for q in w))
 assert len(w)==100 and all(j['checked_points']==j['points'] and not j['no_solve'] and math.isfinite(j['accepted_eta']) and j['accepted_eta']<=1e-10 for j in w)
 print('FINISHED',mode,'n=100','wall_ms=%.6f'%metrics['full_ms'],'eta_max=%.3g'%max(j['accepted_eta']for j in w))
if __name__=='__main__':main(*sys.argv[1:])
