from metrics import *
from collections import defaultdict
def logs(id,folder=None,machines=nodes):
    for machine in machines:
        with tarfile.open(f'{machine}-{id}.tgz') as z:
            for m in z:
                if not m.isfile() or not m.name.endswith('.log') or not m.name.startswith((folder or id)+'/'):continue
                if m.name.split('/')[-1].split('.')[0] in ('ncu','build','refs') or m.name.startswith('pilot/ns'):continue
                t=load(z,m.name)
                head={'node':machine,'label':Path(m.name).stem}
                if not t.strip() or not t.strip().splitlines()[-1].startswith('PASS'):
                    yield dict(**head,status='failed',reason=' '.join(t.strip().splitlines()[-2:])[:320])
                else:yield dict(**head,status='pass',**parse(t))
def show(id):
    dev=list(logs(id))
    save_var('runs_'+id+'.csv',dev)
    for x in dev:
        if x['status']!='pass':print('FAILED',x['label'],x['reason'][-95:])
    return [x for x in dev if x['status']=='pass']
if __name__=='__main__':
    for tag in sys.argv[1:]:show(tag)
