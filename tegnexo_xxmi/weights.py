"""Weight operations independent of Blender for testing."""
import math

def summarize(rows, names, epsilon=1e-5):
    totals=dict.fromkeys(names,0.0); empty=invalid=nonunit=0
    for row in rows:
        valid=[(n,w) for n,w in row if math.isfinite(w) and w>0]
        invalid+=sum(not math.isfinite(w) or w<0 for n,w in row)
        total=sum(w for n,w in valid)
        if total<=epsilon: empty+=1
        elif abs(total-1)>epsilon: nonunit+=1
        for n,w in valid: totals[n]=totals.get(n,0)+w
    return dict(unweighted=empty,invalid=invalid,nonunit=nonunit,totals=totals)

def normalized(row):
    total=sum(w for _,w in row if math.isfinite(w) and w>0)
    return [(n,w/total) for n,w in row if math.isfinite(w) and w>0] if total else []

def resolve_mapping(names,bones,explicit):
    unknown=set(explicit)-set(names)
    if unknown: raise ValueError('Unknown source groups: '+', '.join(sorted(unknown)))
    result={n:explicit.get(n,n) for n in names}
    missing={n:b for n,b in result.items() if b not in bones}
    return result,missing
