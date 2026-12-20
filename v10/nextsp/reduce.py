"""Derive the independent MOS-internal blocks and the constraint graph
from the verified CSC signature. No numerical trajectory is read."""
from pathlib import Path as P
import sys,json
sys.path.insert(0,str(P('planlab').resolve()))
import emit,solve
def generate():
    t=emit.grab();emit.decode(t)
    ap,ai,*_=solve.data(t)
    A={(ai[z],j):z for j in range(126)for z in range(ap[j],ap[j+1])}
    assert len(A)==758
    def get(i,j):return A.get((i,j),758)
    parent,child=[3,3,3,3,1],[7,5,1,0,2]
    group=[0 if j in child+[3]else 1 if j==4 else 2 if j==6 else j-5 for j in range(29)]
    assert sorted(set(group))==list(range(24))
    blocks=[];inc=[];src=[]
    for e,(u,v)in enumerate(zip(child,parent)):
        j=e+121
        assert {i for i in range(126)if (i,j)in A}=={i for i in range(126)if (j,i)in A}=={u,v}
        src.extend((A[j,u],A[j,v],A[u,j],A[v,j]))
    for k in range(29,121,2):
        ids=(k,k+1)
        adj=[i for i in range(29)if any((i,j)in A or(j,i)in A for j in ids)]
        assert 1<=len(adj)<=4
        for j in ids:
            assert all((i,j)not in A and(j,i)not in A for i in range(29,121)if i not in ids)
        b=[get(i,j)for i in ids for j in ids]+[len(adj)]
        assert 758 not in b
        blocks.extend(b)
        for j in adj:inc.extend((j,get(k,j),get(k+1,j),get(j,k),get(j,k+1)))
        inc.extend([0,758,758,758,758]*(4-len(adj)))
    outer=[(i*29+j,z)for (i,j),z in A.items()if i<29 and j<29]
    assert len(outer)==76
    q=[('ap',ap),('ai',ai),('child',child),('parent',parent),('group',group),('blocks',blocks),
       ('inc',inc),('source',src),('out',[x for v in outer for x in v])]
    return '\n'.join('static const int rc_'+name+'[]={\n'+',\n'.join(','.join(map(str,v[i:i+26]))for i in range(0,len(v),26))+'};'for name,v in q)+'\n'
if __name__=='__main__':print(len(generate()))
