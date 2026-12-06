"""Ordered open-chain matching, independent of Blender."""
from math import dist

def chain(edges):
    adj={}
    for a,b in edges:
        adj.setdefault(a,set()).add(b); adj.setdefault(b,set()).add(a)
    ends=sorted(k for k,v in adj.items() if len(v)==1)
    if len(ends)!=2 or any(len(v)>2 for v in adj.values()):
        raise ValueError('Select exactly one open, unbranched boundary per mesh')
    out=[ends[0]]
    while True:
        nxt=adj[out[-1]]-set(out[-2:])
        if not nxt: break
        if len(nxt)!=1 or len(out)>=len(adj): raise ValueError('Invalid chain')
        out.append(next(iter(nxt)))
    if len(out)!=len(adj): raise ValueError('Disconnected boundary selection')
    return out

def fractions(points):
    s=[0.0]
    for a,b in zip(points,points[1:]):
        d=dist(a,b)
        if d<=1e-12: raise ValueError('Zero-length boundary edge; clean duplicates first')
        s.append(s[-1]+d)
    return [x/s[-1] for x in s]

def sample(points,times,t):
    from bisect import bisect_right
    i=min(len(times)-2,max(0,bisect_right(times,t)-1)); u=(t-times[i])/(times[i+1]-times[i])
    return tuple(a+(b-a)*u for a,b in zip(points[i],points[i+1]))

def match(a,b):
    ta=fractions(a); tb=fractions(b)
    def cost(p,t): return sum(dist(sample(a,ta,i/32),sample(p,t,i/32))**2 for i in range(33))
    rev=list(reversed(b)); tr=fractions(rev)
    reverse=cost(rev,tr)<cost(b,tb)
    if reverse: b,tb=rev,tr
    ts=sorted(set(ta+tb)); gaps=[dist(sample(a,ta,t),sample(b,tb,t)) for t in ts]
    return reverse,ta,tb,max(gaps)

def strip(ta,tb):
    """Triangulated monotone zipper; indices are (side, index)."""
    i=j=0; out=[]
    while i<len(ta)-1 or j<len(tb)-1:
        if j==len(tb)-1 or (i<len(ta)-1 and ta[i+1]<=tb[j+1]):
            out.append(((0,i),(0,i+1),(1,j))); i+=1
        else:
            out.append(((0,i),(1,j+1),(1,j))); j+=1
    return out


def weld_plan(ta,tb,epsilon=1e-10):
    """Pair near-equal knots across sides only; never collapse same-side vertices.
    Each row contains the exact parameter on each side and existing vertex indices.
    """
    i=j=0; rows=[]
    while i<len(ta) or j<len(tb):
        if i<len(ta) and j<len(tb) and abs(ta[i]-tb[j])<epsilon:
            rows.append((ta[i],tb[j],i,j)); i+=1; j+=1
        elif j==len(tb) or (i<len(ta) and ta[i]<tb[j]):
            rows.append((ta[i],ta[i],i,None)); i+=1
        else:
            rows.append((tb[j],tb[j],None,j)); j+=1
    if any(y[0]<=x[0] or y[1]<=x[1] for x,y in zip(rows,rows[1:])):
        raise ValueError('Ambiguous subdivision knots; clean or simplify boundary')
    return rows
