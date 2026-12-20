"""Secondary tables that include failures, per-column accuracy and sensitivity."""
from report import *
def qualify():
    p=rows('processes.csv')
    r=rows('paired_reference.csv')
    items=[];sweep=[]
    for c in cases:
        sub=[x for x in r if x['case']==c]
        if not sub:continue
        assert len(sub)%2==0
        for ix in range(len(sub)//2):
            q=[x for x in sub if int(x['ix'])==ix]
            assert len(q)==2 and {x['node'] for x in q}==set(nodes)
            row=dict(case=c,column=ix,cpu_eta=max(float(x['eta']) for x in q),cpu_component=max(float(x['component']) for x in q))
            for m in ['v10','cu10g','cu10gir']:
                trial=[x for x in p if x['case']==c and x['phase'] in ('physical','ir_physical') and int(x['rep'])==ix and x['method']==m]
                if m!='cu10gir':assert len(trial)==2
                status=('pass' if len(trial)==2 and all(x['rc']=='0' for x in trial) else
                         'failed' if trial else 'untested')
                row[m+'_status']=status
                if status=='pass':
                    for k in ['io','resident','eta','rel2','component']:
                        row[m+'_'+k]=(max if k in ('eta','rel2','component') else st.mean)(float(x[k]) for x in trial)
            items.append(row)
    assert len(items)==36
    save_var('physical_columns.csv',items)
    for x in items:
        if x['v10_status']=='pass' and x['cu10g_status']=='pass':
            x['speedup']=x['cu10g_io']/x['v10_io']
    print('Physical columns',Counter((x['v10_status'],x['cu10g_status']) for x in items))
    print('Paired by column',sum(x.get('speedup',0)>1 for x in items),'wins of',sum('speedup' in x for x in items))
    ms=rows('methods.csv')
    for c in cases:
        for seq in ['static','perturb','scaled']:
            r=dict(case=c,sequence=seq)
            for m in ['v10','cu10g','cu10gir']:
                t=[x for x in ms if x['case']==c and x['sequence']==seq and x['phase'] in ('static','stress','ir_static','ir_stress') and x['method']==m]
                if m!='cu10gir':assert len(t)==1
                if t and t[0]['valid']=='1':
                    r[m+'_status']='pass'
                    for k in ['eta','rel2','component','io','resident','above_target','corrections','calls']:r[m+'_'+k]=t[0][k]
                else:r[m+'_status']='failed' if t else 'untested'
            sweep.append(r)
    save_var('sensitivity.csv',sweep)
    for seq in ['static','perturb','scaled']:
        ok=[r for r in sweep if r['sequence']==seq]
        print(seq,Counter((x['v10_status'],x['cu10g_status'],x['cu10gir_status']) for x in ok))
    # Context reuse: rotate positions to distribute library initialization.
    sessions=rows('session.csv')
    for x in sessions:
        c=x['case']
        x['target']=targets[c];x['ratio']=targets[c]/float(x['shared_proxy'])
        x['solo_proxy']=next(r['v10_proxy'] for r in rows('summary.csv') if r['case']==c)
    save('session_score.csv',sessions)
def footprints():
    builds={}
    for node in nodes:
        with archive(node,'traces') as z:
            for m in z:
                if not m.isfile() or 'fingerprint' not in m.name:continue
                lines=load(z,m.name).splitlines()
                for l in lines:
                    if 'GPU_sass' in l or 'CPU_text' in l or 'host_rodata' in l:
                        binary,part,sha,*_=l.split()
                        builds[(node,binary,part)]=sha
    assert len(builds)==12,len(builds)
    result=[]
    for binary in ['solver','v10_open']:
        for part in ['GPU_sass','CPU_text','host_rodata']:
            common={n:builds[n,binary,part] for n in nodes}
            assert len(set(common.values()))==1
            result.append(dict(binary=binary,segment=part,**common))
    save('executable_sections.csv',result)
if __name__=='__main__':qualify();footprints()
