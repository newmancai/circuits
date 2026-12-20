"""Batch real netlists, expanding one numeric .data table per transient deck."""
import concurrent.futures as cf
import hashlib, math, os, re, queue, struct, subprocess, tempfile, time
import csv
from pathlib import Path
from dataclasses import dataclass

PTM='6cd923780be8f9762bb4ab9d101ef21dd06b6d59024aa8c0e339cb2d09fb757c'
flags=re.I|re.M

@dataclass
class Case:
    text:str
    signals:list
    stop:float|None
    eligible:bool
    cells:int
    sweep:bool

def stop_time(s):
    m=re.search(r'(?im)^[ \t]*\.tran[ \t]+\S+[ \t]+([^ \t\r\n]+)',s)
    if not m:return None
    z=re.fullmatch(r'([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(meg|[tgkmunpf]?)(?:s)?',m[1].lower())
    if not z:return None
    scale=dict(zip(['','t','g','meg','k','m','u','n','p','f'],[1,1e12,1e9,1e6,1e3,1e-3,1e-6,1e-9,1e-12,1e-15]))
    return float(z[1])*scale[z[2]]

def expand(text):
    # Join SPICE continuation lines in the table, keeping the rest of the deck intact.
    data=re.compile(r'^[ \t]*\.data[ \t]+(\w+)([^\n]*)\n(.*?)^[ \t]*\.enddata[ \t]*$',flags|re.S)
    matches=list(data.finditer(text))
    if not matches:
        if re.search(r'^[ \t]*\.data\b|^[ \t]*\.tran\b.*\bsweep\b',text,flags):
            raise ValueError('expected .tran ... sweep data=name with a numeric .data table')
        return [(text,False)]
    if len(matches)!=1:raise ValueError('only one sweep table per input is supported')
    m=matches[0]
    body=m[2]+'\n'+m[3]
    body=re.sub(r'\n[ \t]*\+[ \t]*',' ',body)
    rows=[l.split() for l in body.splitlines() if l.strip() and not l.lstrip().startswith('*')]
    if len(rows)<2:raise ValueError('empty data sweep')
    header=[k.lower()for k in rows[0]]
    if len(header)!=len(set(header)) or not all(re.fullmatch(r'[a-z_]\w*',k)for k in header):
        raise ValueError('invalid sweep parameter names')
    template=text[:m.start()]+text[m.end():]
    template,count=re.subn(r'^([ \t]*\.tran[ \t]+[^\n]*?)[ \t]+sweep[ \t]+data[ \t]*=[ \t]*'+re.escape(m[1])+r'[ \t]*$',r'\1',template,flags=flags)
    if count!=1:raise ValueError('sweep name or .tran mismatch')
    decl=re.compile(r'^([ \t]*\.param[ \t]+)([a-z_]\w*)[ \t]*=[^\n]*$',flags)
    counters={k:0 for k in header}
    for line in decl.finditer(template):
        k=line[2].lower()
        if k in counters:
            if len(re.findall(r'\w+\s*=',line[0]))!=1:raise ValueError('one swept parameter per .param line required')
            counters[k]+=1
    if any(v>1 for v in counters.values()):raise ValueError('repeated .param declaration')
    out=[]
    for idx,vals in enumerate(rows[1:],1):
        if len(vals)!=len(header) or any(not re.fullmatch(r'[+.0-9eE-]+',v) or not math.isfinite(float(v))for v in vals):
            raise ValueError(f'invalid sweep row {idx}')
        row=dict(zip(header,vals))
        def patch(g):
            k=g[2].lower()
            return g[1]+g[2]+'='+row[k] if k in row else g[0]
        deck=decl.sub(patch,template)
        title,sep,rest=deck.partition('\n')
        extra=''.join(f'.param {k}={row[k]}\n'for k,v in counters.items()if not v)
        out.append((title+sep+extra+rest,True))
    return out

def parse(path):
    text=path.read_text(encoding='utf-8-sig')
    if re.search(r'^[ \t]*\.(?:control|shell|exec)\b',text,flags):
        raise ValueError('use a batch deck without interactive .control commands')
    includes=[]
    def resolve(m):
        filename=m[2].strip('\'"')
        f=(path.parent/filename).resolve(strict=True)
        if '"' in str(f):raise ValueError('quote in include path')
        includes.append(f)
        return m[1]+'"'+str(f)+'"'
    text=re.sub(r'''^([ \t]*\.(?:include|inc|lib)[ \t]+)("[^"]+"|'[^']+'|[^\s]+)''',resolve,text,flags=flags)
    qualified=(len(includes)==1 and hashlib.sha256(includes[0].read_bytes()).hexdigest()==PTM and
               not re.search(r'^[ \t]*\.(?:model|alter|temp|step|dc|ac|op|noise)\b',text,flags))
    for s,sweep in expand(text):
        analysis=re.findall(r'^[ \t]*\.(tran|op|ac|dc)\b',s,flags)
        if len(analysis)!=1:raise ValueError('expected one .tran, .op, .ac or .dc analysis per input')
        trans=analysis[0].lower()=='tran'
        signals=[]
        if trans:
            # A complex .print expression is not a valid .save. Keep it in the deck.
            def save(m):
                items=m[1].split()
                if items and all(re.fullmatch(r'[vi]\([^,\s()]+\)',x,re.I) for x in items):
                    signals.extend(x.lower() for x in items)
                    return '.save '+' '.join(items)
                return m[0]
            s=re.sub(r'^[ \t]*\.print[ \t]+tran[ \t]+([^\n]+)$',save,s,flags=flags)
        if sweep or qualified:
            if not re.search(r'^[ \t]*\.options?\b.*\b(?:klu|sparse)\b',s,flags):
                s=re.sub(r'^[ \t]*\.tran\b',r'.options klu\n.tran',s,flags=flags)
        count=len(re.findall(r'^[ \t]*[mx]\S*',s,flags))
        yield Case(s,signals,stop_time(s),qualified and trans and not sweep,count,sweep)

def validate(raw,case,tsv=None):
    with raw.open('rb') as f:
        header=[]
        while True:
            line=f.readline(65536)
            if line==b'Binary:\n':break
            if not line or len(header)>2000000:raise ValueError('missing binary waveform')
            header.append(line.decode())
        h=''.join(header)
        def count(k):
            m=re.search(r'No\. '+k+r':\s*(\d+)',h)
            if not m or not int(m[1]):raise ValueError('invalid RAW shape')
            return int(m[1])
        n=count('Points');cols=count('Variables')
        variables = h.partition('\nVariables:\n')[2]
        names = []
        for row in variables.splitlines():
            parts = row.split()
            if not parts:
                continue
            if len(parts) < 2 or parts[0] != str(len(names)):
                raise ValueError('invalid RAW variable table')
            names.append(parts[1].lower())
        width=2 if 'Flags: complex' in h else 1
        size=width*cols*8
        if len(names)!=cols or raw.stat().st_size-f.tell()!=n*size:raise ValueError('truncated or multiple waveforms')
        transient=names[0]=='time'
        if case.stop is not None and not transient:raise ValueError('missing transient analysis')
        if any(t.startswith('v(') and t not in names for t in case.signals):raise ValueError('missing requested output voltage')
        writer=None
        if tsv and transient and width==1:
            writer=tsv.open('w')
            order=[0]+[names.index(v) for v in case.signals] if case.signals and all(x in names for x in case.signals) else list(range(cols))
            writer.write('Transient Analysis\n'+'-'*80+'\nIndex\t'+'\t'.join(names[k]for k in order)+'\t\n'+'-'*80+'\n')
        last=-math.inf
        fmt=struct.Struct('<'+str(cols*width)+'d')
        try:
            for i in range(n):
                row=fmt.unpack(f.read(size))
                if not all(map(math.isfinite,row)):raise ValueError('nonfinite waveform')
                if transient and row[0]<=last:raise ValueError('non-increasing time')
                last=row[0]
                if writer:writer.write(str(i)+'\t'+'\t'.join(f'{row[k]:.16e}' for k in order)+'\t\n')
        finally:
            if writer:writer.close()
        if case.stop is not None and not math.isclose(last,case.stop,rel_tol=1e-10,abs_tol=1e-24):
            raise ValueError('incomplete transient')
    return n

def native_sweep(w,files,tmp,result,cores,fast,note):
    # Only a shape prefilter here. The native executable independently verifies
    # the template, analysis, library, row count, numeric fields and solver image.
    nv=w/'fastsrc/nvMain'
    if not (fast and len(files)==1
            and (nv/'simulate').is_file() and (nv/'client').is_file()):return False
    first=next((i for i in cores if set(range(i,i+16)).issubset(cores)),None)
    if first is None or 'avx512f' not in Path('/proc/cpuinfo').read_text():return False
    lib='bc018_v1p14_rev2_minimal.lib'
    model=files[0].parent/lib
    if not model.is_file() or b'.data ps' not in files[0].read_bytes():return False
    ctx=tmp/'batch';ctx.mkdir()
    (ctx/'nvMain').symlink_to(nv,target_is_directory=True)
    (ctx/'public100.sp').symlink_to(files[0])
    (ctx/lib).symlink_to(model)
    env={k:v for k,v in os.environ.items()if not k.startswith(('NS_','H2_','SPICE_','NX_'))}
    env.update(NS_POLICY='0',NS_NOCLONE='1',NS_TIGHT='2',NS_CROSS='2',NS_CHECKDC='1',
               NS_GUARD='2',NS_MESH='5',NS_GUIDE='1',NS_BANK='0')
    r=subprocess.run(['taskset','-c',f'{first}-{first+15}','nvMain/simulate','batchout','.'],
                     cwd=ctx,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    if r.returncode:
        note('native sweep declined, using generic ngspice: '+r.stdout[-140:])
        return False
    d=ctx/'batchout'
    try:
        with (d/'timing.csv').open()as f:metrics=next(csv.DictReader(f))
        if not float(metrics['eta'])<=1.e-10:raise ValueError('residual')
        expected=Case('', ['v(v_out)','v(v_inp)'],5.e-5,False,0,True)
        for i in range(1,101):
            validate(d/f'test_{i:03d}.raw',expected)
            if not (d/f'test_{i:03d}_tran.out').is_file():raise ValueError('missing output')
    except (KeyError,ValueError,OSError,StopIteration)as e:
        note(f'CPU retry after native sweep validation failed ({e})')
        return False
    for i in range(1,101):
        for suffix in ('.raw','_tran.out'):
            f=d/f'test_{i:03d}{suffix}'
            f.rename(result/f.name)
    note('backend=V10-CPU math=pathchecked1t2 full_ms='+metrics['full_ms']+' max_eta='+metrics['eta'])
    return True

def simulate(root,files,tmp,fast,note):
    w=root/'work'
    if not (w/'orig').exists():raise RuntimeError('please run spicex install first')
    result=tmp/'results';result.mkdir()
    cores=sorted(os.sched_getaffinity(0))
    if native_sweep(w,files,tmp,result,cores,fast,note):
        return 'completed 100 simulations with adaptive prediction'
    jobs=[case for f in files for case in parse(f)]
    use_gpu=(fast and len(cores)>1 and (w/'service-compact').exists() and (w/'client-compact').exists()
             and os.environ.get('CUDA_VISIBLE_DEVICES','0') not in ('','-1')
             and sum(x.cells for x in jobs if x.eligible)>=200)
    n=min(len(jobs),12 if use_gpu else 16,len(cores)-int(use_gpu))
    pool=queue.Queue()
    for i in sorted(range(len(jobs)),key=lambda i:-jobs[i].cells):pool.put(i)
    svc=None;shared=None;fallbacks=[];accelerated=[]
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',LC_ALL='C')
    start=time.perf_counter()
    if use_gpu:
        try:
            shared=tempfile.NamedTemporaryFile(dir='/dev/shm',prefix='spicex-')
            env['V11_PATH']=shared.name
            svc=subprocess.Popen(['taskset','-c',str(cores[n]),w/'service-compact',str(n),str(n),'0'],
                                 env=env,cwd=tmp,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            if svc.stdout.readline().strip()!='READY':raise RuntimeError('startup failed')
        except (OSError,RuntimeError) as e:
            if svc:svc.stdin.close(); svc.wait()
            svc=None; note(f'GPU unavailable ({e}), rerunning on CPU')
    backend = 'ngspice-system' if (w/'orig').is_symlink() else 'ngspice47'
    note(f'backend={backend} workers={n} cases={len(jobs)} V11={bool(svc)} ready_s={time.perf_counter()-start:.6f}')
    def worker(lane):
        os.sched_setaffinity(0,{cores[lane]})
        while True:
            try:i=pool.get_nowait()
            except queue.Empty:return
            case=jobs[i]
            gpu=bool(svc and case.eligible)
            name=f'test_{i+1:03d}'
            target=result/(name+'.raw')
            for attempt in range(2 if gpu else 1):
                device=gpu and not attempt
                d=tmp/f'{i}-{attempt}';d.mkdir()
                (d/'input.sp').write_text(case.text)
                cfg=dict(env,V11_MODE='gpu' if device else 'stock',V11_LANE=str(lane))
                try:
                    with (d/'log').open('wb') as f:
                        p=subprocess.run([w/('client-compact' if device else 'orig'),'-n','-b','-r','data.raw','input.sp'],
                                         cwd=d,env=cfg,stdout=f,stderr=subprocess.STDOUT)
                    log=(d/'log').read_text(errors='replace')
                    if p.returncode or 'aborted' in log.lower() or 'fatal error' in log.lower() or not (d/'data.raw').is_file():
                        raise RuntimeError(f'{name} simulation failed {log[:450]}')
                    if device:
                        metrics=(d/'metrics').read_text().split()
                        if not metrics or metrics[0]!='1' or int(metrics[-1])<=0:raise ValueError('device class guard')
                    validate(d/'data.raw',case,result/(name+'_tran.out') if case.sweep else None)
                    (d/'data.raw').rename(target)
                    if device:accelerated.append(name)
                    break
                except (ValueError,RuntimeError,OSError) as e:
                    if not device:raise
                    fallbacks.append(name);note(f'{name} CPU retry after {e}')
    try:
        with cf.ThreadPoolExecutor(max_workers=n) as executor:list(executor.map(worker,range(n)))
    finally:
        if svc:
            svc.stdin.close()
            if svc.wait(timeout=30):note('GPU service terminated abnormally')
        if shared:shared.close()
    note(f'gpu_cases={len(accelerated)} cpu_retries={len(fallbacks)}')
    if (tmp/'service.csv').exists():note((tmp/'service.csv').read_text().strip())
    return f'completed {len(jobs)} simulation(s)'
