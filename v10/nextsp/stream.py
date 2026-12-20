"""Replay or execute arrivals on a common 16-core allocation.
No IPC across machines. A separate process tree owns each incoming table.
CPU and CUDA policies get the same arrivals, bank count and CPU affinity.
Use queue JSON [{"at_ms":0,"root":"publicsrc/task2"}, ...] or a named pattern.
No waveforms or reference data are read to make a placement decision."""
from multibatch import topology,mask,percent
from series import ADAPTIVE,CPU
from measure import *
from hybrid import Service,metrics,now
RICH=ADAPTIVE+'_tr-4_span-16_tpoll-30_trnice-0_pool-100_stick-100_patch-3'
POLICIES={'v2':'v2','cpu':CPU,'dc':ADAPTIVE,'pin':ADAPTIVE.replace('gpu-3','gpu-1'),
          'all':RICH,'fixed':RICH.replace('gpu-3','gpu-1'),
          'flow':RICH+'_fleet-120','auto':RICH+'_fleet-120',
          'autofixed':RICH.replace('gpu-3','gpu-1'),'autodc':ADAPTIVE,
          'one':RICH+'_fleet-120','two':RICH+'_fleet-120','eager':RICH+'_fleet-120',
          'yield1':RICH+'_fleet-120','yield4':RICH+'_fleet-120',
          'fast':RICH+'_fleet-120_rank-0',
          'soft':RICH.replace('_nice-15','_nice-5')+'_fleet-120',
          'cut':RICH+'_fleet-120_off-120',
          'hold':RICH+'_fleet-108_off-32',
          'check':RICH+'_fleet-120_verify-1',
          'limit2':RICH+'_fleet-120','limit3':RICH+'_fleet-120',
          'elastic':RICH+'_fleet-120','paced':RICH+'_fleet-120',
          'cadence':RICH+'_fleet-120','balance':RICH+'_fleet-120',
          'cadfixed':RICH.replace('gpu-3','gpu-1')+'_fleet-0'}
POLICIES.update({
    'home':POLICIES['flow']+'_home-1',
    'homesend':POLICIES['flow']+'_home-2',
    'napdc':POLICIES['fixed']+'_nap-1',
    'naptr':POLICIES['fixed']+'_nap-2',
    'nap':POLICIES['fixed']+'_nap-3',
    'naplong':POLICIES['fixed']+'_nap-7',
    'napflow':POLICIES['flow']+'_nap-3',
    'napauto':POLICIES['fixed']+'_nap-3',
    'autoestimate':POLICIES['flow']+'_nap-3',
    'autohome':POLICIES['flow']+'_home-1_nap-3',
    'homelead':POLICIES['flow']+'_home-1_nap-3',
    'backlog':POLICIES['flow']+'_nap-3',
    'backbare':POLICIES['flow'],
    # Matched placement ablations with process-shared dependency notification.
    'offroot':POLICIES['fixed']+'_rootcpu-0',
    'offflow':POLICIES['flow']+'_rootcpu-0',
    'offnap':POLICIES['fixed']+'_rootcpu-0_nap-3',
})
for basis,route in [('tile','fixed'),('step','flow'),('edge','nap')]:
    for param in [0,3,7,11,15]:
        POLICIES[basis+str(param)]=POLICIES[route].replace('_patch-3','_patch-'+str(param))
        POLICIES[basis+'check'+str(param)]=POLICIES[basis+str(param)]+'_verify-1'
for prefix,name in [('ready','tile15'),('basewake','tile3'),('balancewake','step15'),('dcwake','dc'),('alarm','edge15'),('loadwake','all')]:
    for flag in range(6):
        POLICIES[prefix+str(flag)]=POLICIES[name]+'_wake-'+str(flag)
POLICIES['notify']=POLICIES['ready1']
POLICIES['pressure']=POLICIES['ready4']
POLICIES['engage']=POLICIES['ready4']
POLICIES['throughput']=POLICIES['alarm4']
POLICIES['engagefixed']=POLICIES['ready0']
POLICIES['engageall']=POLICIES['ready1']
def accounting(service):
    # Include waited descendants and, for a warm experiment, the still
    # running process that owns the GPU queues. The latter uses kernel
    # ticks, so short traces have coarser service CPU accounting.
    import resource
    a=resource.getrusage(resource.RUSAGE_CHILDREN)
    b=resource.getrusage(resource.RUSAGE_SELF)
    s=0.
    if service:
        data=P('/proc',str(service.proc.pid),'stat').read_text().rsplit(')',1)[1].split()
        s=(int(data[11])+int(data[12]))/os.sysconf('SC_CLK_TCK')
    return a.ru_utime+b.ru_utime,a.ru_stime+b.ru_stime,s,a.ru_nvcsw+b.ru_nvcsw,a.ru_nivcsw+b.ru_nivcsw
class Admission:
    """The duration attributed to a bank is the integral of dt / running.
    It estimates one more table's share of a busy server. Only completed
    banks update the estimate. Neither future arrivals nor solver traces
    are available here. The transient controller sees only live stages.
    """
    def __init__(self,method,width):
        self.limit=min(width,{'limit2':2,'limit3':3}.get(method,width))
        self.method=method;self.last=-math.inf;self.unit=130.
        self.previous=0.;self.charge=0.
    def advance(self,t,running):
        if running:self.charge+=(t-self.previous)/running
        self.previous=t
    def allow(self,t,age,running):
        if running>=self.limit:return False
        if running<=1:return True
        if self.method=='elastic':
            return age>=self.unit*(.5 if running==2 else 1.5)
        if self.method=='paced':
            return age>=self.unit or t-self.last>=.5*self.unit
        # When two tables are already active, spread later admissions by
        # one measured table share. An exit that frees the second bank
        # immediately permits a launch. No user-visible arrivals are moved.
        if self.method in ('cadence','cadfixed'):
            return t-self.last>=self.unit
        if self.method=='balance':
            return t-self.last>=(running-1)*.5*self.unit
        return True
    def finish(self,start):
        v=self.charge-start
        self.unit=.75*self.unit+.25*max(40.,min(v,500.))
        return v
def with_math(choice,model=None):
    # Apply the same requested mathematics to CPU admission, CUDA work,
    # and the final queue drain. Never allow load to select tolerances.
    if model is None:model=os.environ.get('NX_MATH','strict')
    if model=='strict':return choice
    if choice=='v2':raise ValueError('V2 does not implement NX_MATH')
    guide=re.fullmatch(r'path(checked)?([1-9])t([12])',model)
    if guide:
        model=('meshchecked' if guide[1] else 'mesh')+guide[3]
    m=re.fullmatch(r'(native|vector|state|wood|checked|checkedwood|checkedvector|guarded|guardchecked|mesh|meshchecked)([12])',model)
    if not m:raise ValueError('Use strict or a supported predictor with TRTOL 1 or 2')
    mode,level=m.groups()
    extra='_tight-'+level
    if mode!='native':
        seed={'vector':1,'checkedvector':1,'state':2,'checked':2,'wood':4,'checkedwood':4,'guarded':1,'guardchecked':2,'mesh':1,'meshchecked':2}[mode]
        extra+='_cross-'+str(seed)
        if 'checked'in mode:extra+='_checkdc-1'
        if mode.startswith(('guard','mesh')):extra+='_guard-2'
        if mode.startswith('mesh'):extra+='_mesh-5'
    base='_'.join(a for a in choice.split('_')if not a.startswith(('split-','width-','fan-')))
    return base+'_noclone-1'+extra+('_guide-'+guide[2] if guide else '')
def submit(tag,exe,d,cards,width,arrivals,method,service=None,model=None):
    # The queue description is available at admission. File reads, executable
    # integrity checks, circuit preparation, I/O and child exits are all timed.
    assert method in POLICIES and 1<=width<=4 and 0<=cards<=8
    cores=os.sched_getaffinity(0)
    assert len(cores)==16 and max(cores)-min(cores)==15
    first=min(cores);node=topology(first)
    assert all(0<=t<=86400000 and math.isfinite(t)for t,_ in arrivals)
    assert arrivals and len(arrivals)<=4096 and all(a[0]<=b[0]for a,b in zip(arrivals,arrivals[1:]))
    d=P(d);d.mkdir(mode=0o700)
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,70}',d.name):raise ValueError(d)
    choice=POLICIES[method]
    with_math(choice,model)
    recovery=os.getenv('NX_RECOVERY','0')
    if recovery not in ('0','1','7','8','9','10','11'):raise ValueError('NX_RECOVERY=0, 1, 7, 8, 9, 10 or 11')
    if recovery!='0' and choice=='v2':raise ValueError('V2 has no adaptive re-integration')
    suffix=''if recovery=='0'else '_regrid-'+('6'if recovery=='1'else recovery)+'_div-16'
    choice+=suffix
    gpu='gpu-'in choice
    asynchronous=method in ('auto','autofixed','autodc','one','two','eager','yield1','yield4','napauto','backlog','backbare','autoestimate','autohome')
    asynchronous=asynchronous or method in ('engage','throughput','engagefixed','engageall')
    cap={'two':2,'eager':width,'yield4':width}.get(method,1 if asynchronous else width)
    if gpu and not cards and not asynchronous:raise ValueError('No cards')
    floor=int(os.getenv('NX_BOOT_FLOOR','8'))
    if not 1<=floor<=4096:raise ValueError('NX_BOOT_FLOOR must be within 1..4096')
    create=gpu and service is None and cards and (not asynchronous or len(arrivals)>=floor)
    if asynchronous and not P(exe,'resident').is_file():create=False
    own=service is None;server=service if gpu else None
    if own and re.search(r'_wake-[1345]',choice)and not int(os.getenv('NX_RELAYS','0')):os.environ['NX_RELAYS']='1'
    os.environ['NX_SLOTS']=str(100*width)
    free=list(range(width));busy={};complete=[];j=0
    boot=shutdown=0.;startup_error=''
    adm=Admission(method,width)
    resource_start=accounting(service)
    t0=now()
    try:
        if create:server=Service(str(P(exe)/'resident'),cards,d/'service.log',defer=asynchronous)
        while j<len(arrivals) or busy:
            for bank in list(busy):
                child,fp,rec=busy[bank]
                code=child.poll()
                if code is None:continue
                elapsed=(now()-t0)*1.e-6
                adm.advance(elapsed,len(busy))
                rec['share_ms']=adm.finish(rec.pop('share_start'))
                fp.close();del busy[bank];free.append(bank)
                output=P(rec['tmp'])
                if code:raise RuntimeError((code,rec['tmp'],fp.name))
                output.rename(d/f"b{rec['idx']:04d}")
                rec.update(exit_ms=elapsed,response_ms=elapsed-rec['at_ms'],run_ms=elapsed-rec['start_ms'])
                complete.append(rec)
            while free and j<len(arrivals) and (now()-t0)>=arrivals[j][0]*1.e6:
                at,root=arrivals[j]
                tm=(now()-t0)*1.e-6
                if not adm.allow(tm,tm-at,len(busy)):break
                try:active=bool(server and server.wait_ready(0))
                except (RuntimeError,TimeoutError):
                    if not asynchronous:raise
                    startup_error='service failed to initialize';server=None;active=False
                # Saturating all sixteen cores during CUDA initialization can
                # cost more than the gain from accelerator use. Limit only
                # concurrent CPU-only tables while the sidecar is starting.
                if server and not active and len(busy)>=cap:break
                bank=free.pop(0)
                selected=choice if not gpu or active else CPU+suffix
                if active and method in ('backlog','backbare'):
                    # Count only heads that have already arrived. If the
                    # remaining banks can all be filled, grant this table
                    # a fixed placement. Otherwise let each worker react to
                    # live pressure, including at the end of a busy period.
                    marginal=j+len(free)
                    if marginal<len(arrivals)and arrivals[marginal][0]<=tm:
                        selected=POLICIES['nap'if method=='backlog'else 'fixed']+suffix
                selected=with_math(selected,model)
                env=options(selected)
                env.update(CPUS=mask(first),NS_BANK=str(bank),NS_NUMA=str(node))
                if active:env.update(server.env())
                tmp=f'{d.name}_t{j:04d}'
                if P(tmp).exists():raise FileExistsError(tmp)
                fp=(d/f'b{j:04d}.log').open('wb')
                rec=dict(idx=j,root=str(root),at_ms=at,bank=bank,tmp=tmp,
                         backend=selected,gpu_available=int(active))
                rec['start_ms']=(now()-t0)*1e-6
                adm.advance(rec['start_ms'],len(busy));adm.last=rec['start_ms']
                rec.update(share_start=adm.charge,other=len(busy),estimated_ms=adm.unit)
                rec['queue_ms']=rec['start_ms']-at
                binary='single_cpu'if selected=='v2'else tag
                # CPU-only jobs that overlap context setup can voluntarily
                # yield to the loader. No process gets elevated privileges.
                cmd=[binary+'/simulate',tmp,str(root)]
                if server and not active and method in ('yield1','yield4'):
                    cmd=['nice','-n','12']+cmd
                try:worker=sp.Popen(cmd,env=env,stdout=fp,stderr=sp.STDOUT)
                except BaseException:fp.close();raise
                busy[bank]=(worker,fp,rec)
                j+=1
            if busy:time.sleep(.00015)
            elif j<len(arrivals):time.sleep(max(0,(arrivals[j][0]-(now()-t0)*1e-6)/1000))
    finally:
        for child,fp,rec in busy.values():
            child.wait();fp.close()
        if own and server:
            shutdown=server.close();boot=server.startup
    wall=(now()-t0)*1.e-6
    user,system,gpu_host,voluntary,involuntary=[b-a for a,b in zip(resource_start,accounting(service))]
    complete.sort(key=lambda r:r['idx'])
    assert len(complete)==len(arrivals)
    respond=[]
    for rec in complete:
        b=d/f"b{rec['idx']:04d}"
        m,=load(b/'timing.csv')
        assert float(m['eta'])<=1e-10 and sha((b/'input.plan').read_bytes())==m['plan']
        events=load(b/'events.csv')
        assert len(events)==100
        ms=[(int(e['export_ns'])-t0)*1e-6-rec['at_ms'] for e in events]
        assert min(ms)>=0 and max(ms)<=rec['response_ms']
        respond.extend(ms)
        rec.update(full_ms=float(m['full_ms']),points=int(m['points']),eta=float(m['eta']),
                   retries=int(m['retries']),first_out_ms=min(ms),last_out_ms=max(ms))
    save(d/'requests.csv',complete)
    report=dict(mode=method,n=len(complete),wall_ms=wall,device_batches=sum(x['gpu_available']for x in complete),
                started_ms=boot,stopped_ms=shutdown,last_exit_ms=max(t['exit_ms'] for t in complete),
                cases_s=len(complete)*100000./wall,queue_ms=st.mean(x['queue_ms']for x in complete),
                p50_ms=percent(respond,50),p95_ms=percent(respond,95),p99_ms=percent(respond,99),
                max_response_ms=max(x['response_ms']for x in complete),
                max_eta=max(x['eta']for x in complete),retries=sum(x['retries']for x in complete),
                error=startup_error,life='inclusive'if own else 'warm')
    report.update(user_s=user,system_s=system,service_s=gpu_host,total_cpu_s=user+system+gpu_host,
                  busy_cores=1000*(user+system+gpu_host)/wall,voluntary=voluntary,involuntary=involuntary)
    (d/'summary.json').write_text(json.dumps(report,indent=2))
    return report,complete
def queue(spec):
    if spec.startswith('single-'):return [(0.,spec[7:])]
    if spec.startswith('repeat-'):
        return [(0.,'publicsrc/task2')]*int(spec[7:])
    q=json.loads(P(spec).read_bytes())
    return [(float(i['at_ms']),i['root'])for i in q]
def main(tag,exe,d,cards,width,method,spec):
    r,t=submit(tag,exe,P(d),int(cards),int(width),queue(spec),method)
    print('STREAM',json.dumps(r))
if __name__=='__main__':main(*sys.argv[1:])
