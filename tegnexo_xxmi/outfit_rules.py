"""Conservative parser for numeric XXMI visibility conditions; never executes INI code."""
import re

def evaluate(expr, values):
    tokens=re.findall(r'\$\w+|==|!=|&&|\|\||[()]|-?\d+|[^\s]',expr)
    i=0
    def atom():
        nonlocal i
        t=tokens[i]; i+=1
        if t=='(':
            v=orr()
            if tokens[i]!=')': raise ValueError()
            i+=1; return v
        op=tokens[i]; rhs=tokens[i+1]; i+=2
        if op not in ('==','!=') or t.lower() not in values: raise ValueError()
        return (values[t.lower()]==int(rhs)) == (op=='==')
    def andd():
        nonlocal i
        v=atom()
        while i<len(tokens) and tokens[i]=='&&':
            i+=1; b=atom(); v=v and b
        return v
    def orr():
        nonlocal i
        v=andd()
        while i<len(tokens) and tokens[i]=='||':
            i+=1; b=andd(); v=v or b
        return v
    try:
        v=orr(); return v if i==len(tokens) else None
    except (ValueError,IndexError,KeyError): return None

def discover(sections):
    defaults={}; choices={}; rules={}
    for line in sections.get('constants',[]):
        m=re.fullmatch(r'global\s+persist\s+(\$\w+)\s*=\s*(-?\d+)',line,re.I)
        if m: defaults[m[1].lower()]=int(m[2])
    for name,lines in sections.items():
        if name.startswith('key'):
            for line in lines:
                m=re.fullmatch(r'(\$\w+)\s*=\s*(-?\d+(?:\s*,\s*-?\d+)+)',line)
                if m and m[1].lower() in defaults: choices[m[1].lower()]=list(dict.fromkeys([defaults[m[1].lower()]]+[int(x) for x in m[2].split(',')]))
        stack=[]; ib=None; malformed=False; local={}
        for line in lines:
            line=line.split(';')[0].strip(); low=line.lower()
            m=re.fullmatch(r'ib\s*=\s*(\w+)',low)
            if m: ib=m[1]
            if low.startswith('if '): stack.append(([line[3:]],line[3:]))
            elif low.startswith('else if ') or low=='else':
                if not stack: malformed=True; continue
                prev,_=stack.pop(); expr=line[8:] if low.startswith('else if ') else None
                # Store branch exclusions separately, without adding unsupported NOT syntax.
                stack.append((prev+([expr] if expr else []),expr))
            elif low=='endif':
                if stack: stack.pop()
                else: malformed=True
            else:
                m=re.fullmatch(r'drawindexed\s*=\s*(\d+)\s*,\s*(\d+)\s*,\s*(-?\d+)',low)
                if m and ib:
                    key=(ib,*map(int,m.groups())); path=[]
                    for prev,cur in stack:
                        path.extend([[p,False] for p in (prev[:-1] if cur is not None else prev)])
                        if cur is not None: path.append([cur,True])
                    local.setdefault(key,[]).append(path)
        if not malformed and not stack:
            for k,v in local.items(): rules.setdefault(k,[]).extend(v)
    return defaults,choices,rules

def visible(paths,values):
    if paths is None: return None
    unknown=False
    for path in paths:
        results=[evaluate(e,values) for e,w in path]
        if any(r is not None and r!=w for r,(_,w) in zip(results,path)): continue
        if all(r is not None for r in results): return True
        unknown=True
    return None if unknown else False

def category(label):
    s=re.sub(r'[^a-z0-9]','',label.lower())
    if re.fullmatch(r'(body|legs|arms|head|face|hair|hands|feet)[a-z]?\d*',s): return 'Base Character'
    if any(x in s for x in ('jacket','skirt','corset','leotard','sleeve','shorts','shirt','pants','dress','shoe','boot','thong','stocking')) or re.fullmatch(r'top[a-z]?\d*',s): return 'Clothing'
    if any(x in s for x in ('glove','necklace','earring','bracelet','accessory','ribbon','belt')): return 'Accessories'
    return 'Unclassified'
