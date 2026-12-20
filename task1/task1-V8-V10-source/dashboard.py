"""Build the offline report from audited CSV files only."""
from extended import *
def numeric(s):
    try:
        n=float(s)
        assert math.isfinite(n)
        if int(n)==n:return int(n)
        return float('%.8g'%n)
    except (TypeError,ValueError):return s
def select(r,cols):return {k:numeric(r[k]) for k in cols.split() if r.get(k,'')!=''}
def data():
    base={}
    for r in source+follow:
        c=r['case']
        base[c]=dict(**select(r,'case cohort n mtx_entries group type url'),doc=targets.get(c),models={},bench={},stress={},kernel=[])
    cols='valid attempts passed io resident proxy first eta component rel2 lu levels useful bytes io_min io_max route corrections chosen_id'
    for r in rows('methods.csv'):
        if r['phase'] in ('static','ir_static'):
            base[r['case']]['models'][r['method']]=select(r,cols)
    for fn in ['rival_methods']:
        for r in rows(fn+'.csv'):
            if r['method']!='kluir':base[r['case']]['models'][r['method']]=select(r,cols)
    for r in rows('extended_methods.csv'):
        q=base[r['case']];m=r['method']
        if r['phase'] in ('static','cpu'):
            if m in ('v10','plus','cu10g'):q['bench'][m]=select(r,cols)
            if r['case'] in newcases or m=='plus':q['models'][m]=select(r,cols)
        else:q['stress'].setdefault(r['phase'],{})[m]=select(r,'valid rel2 eta io')
    for r in rows('methods.csv'):
        if r['phase']=='stress':
            base[r['case']]['stress'].setdefault(r['sequence'],{})[r['method']]=select(r,'valid rel2 eta io')
    for r in rows('open_policy.csv'):
        if r['sequence']=='static':base[r['case']]['mix']=select(r,cols+' backend additional')
    for entry in base.values():
        entry['models']={k:v for k,v in entry['models'].items() if not k.startswith('ck')}
    for r in rows('isolated.csv'):
        base[r['case']]['models'][r['method']]=select(r,cols)
    for r in rows('profile_kernels.csv'):
        if not r['case'].endswith('-10-main'):continue
        base[r['case'][:-8]]['kernel'].append(select(r,'kernel launches ms share time_weighted_sms under_quarter median_span_ms'))
    for r in rows('all_columns.csv' if Path('all_columns.csv').is_file() else 'verified_rhs.csv'):
        q=base[r['case']].setdefault('r',{})
        q.setdefault(int(r.get('rep',r.get('column'))),{})[r['method']]=select(r,'valid eta rel2 io')
    return base
if __name__=='__main__':
    html=Path('dashboard.template.html').read_text(encoding='utf8')
    assert html.count('__DATA__')==1
    pack=json.dumps(data(),ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    html=html.replace('__DATA__',pack)
    ng=[]
    for c in ('adder','ro17','c432'):
        q={r['method']:r for r in rows('ngspice.csv') if r['case']==c}
        a=q['v10']
        ng.append(dict(case=c,count=int(a['instances']),frames=int(a['frames']),gpu=float(a['mean_us']),
                       total=float(a['first_plus_rest_ms']),cu=float(q['cu10g']['mean_us']),
                       cpu=min(float(r['mean_us']) for k,r in q.items() if k.startswith(('ck','klu')))))
    html=html.replace('__NG__',json.dumps(ng,allow_nan=False))
    Path('explore.html').write_bytes(html.encode('utf8'))
    print('explore.html',len(html.encode()))
