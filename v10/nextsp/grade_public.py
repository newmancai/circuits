"""Grade every distinct set of 100 outputs after measuring Public100."""
from measure import P,load,save,sys
import check_waves
def main(tag):
    src=P(tag)
    out=src/'graded'
    out.mkdir()
    rows=load(src/'runs.csv')
    grading=[];cache={}
    for r in rows:
        key=r['signature']
        if key in cache:continue
        name=r['batch']
        v=check_waves.run(P('.'),str(src/name),P('publicsrc/task2'),str(src/'stock'),out/name,cores=12)
        assert key==v['signature']
        cache[key]=name
        grading.append(dict(arm=r['arm'],first=name,**v))
    save(out/'index.csv',grading)
    print('GRADED',len(cache))
if __name__=='__main__':main(sys.argv[1])
