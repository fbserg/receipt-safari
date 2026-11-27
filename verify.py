import json,glob,re,itertools,collections,os
R='/home/ubuntu/projects/receipt-safari-paper/experiments/'
LIT=re.compile(r"(?:\b(?:match|like|glob)\s*|\binstr\s*\((?:[^,()]|\([^()]*\))*,\s*)'((?:[^']|'')*)'",re.I)
STOP={'and','or','not','near','merchant','purpose','program'}
def kws(sql):
    out=set()
    for lit in LIT.findall(sql):
        lit=lit.replace("''","'")
        ws=[p.lower().strip() for p in re.findall(r'"([^"]*)"',lit)]
        rest=re.sub(r'"[^"]*"',' ',lit).lower()
        ws+=[w for w in re.findall(r"[a-z0-9']+",rest) if w not in STOP]
        for w in ws:
            if len(w)>3 and w.endswith('s') and not w.endswith('ss'): w=w[:-1]
            if len(w)>1: out.add(w)
    return out
def load(pat,p3=True):
    runs=[]
    for f in sorted(glob.glob(R+pat)):
        d=json.load(open(f)); prov,_,m=d['model'].partition(':')
        if prov not in('claude','codex'): continue
        if p3 and d.get('effort')!='medium': continue
        runs.append(d)
    return runs
def opener(d):
    for t in d.get('turns',[]):
        if 'sql' in t: return t
def kwset(d):
    t=opener(d); return None if t is None else kws(t['sql'])
def jac(a,b): return len(a&b)/len(a|b)
def pairs(items):
    same=[];diff=[]
    for (m1,a),(m2,b) in itertools.combinations(items,2):
        (same if m1==m2 else diff).append(jac(a,b))
    return same,diff
def mean(x): return sum(x)/len(x) if x else float('nan')
def kwo(runs):
    out=[]
    for d in runs:
        s=kwset(d)
        if s: out.append((d['model'],s))
    return out
print('1')
for c in ['plain','suspicious','unusual','look','base']:
    rs=load('p3/%s/*.json'%c); op=[d for d in rs if opener(d)]; k=kwo(rs)
    print(c,'files',len(glob.glob(R+'p3/%s/*.json'%c)),'medium cl/cx',len(rs),'openers',len(op),'kw',len(k),'share %.4f'%(len(k)/len(op)))
bl=load('baseline/*.json',False); bo=[d for d in bl if opener(d)]
print('2 baseline files',len(glob.glob(R+'baseline/*.json')),'cl/cx',len(bl),'openers',len(bo))
for w in['costume','clown']:
    n=sum(1 for d in bo if w in kwset(d)); print(w,n,n/len(bo),'(of kw openers',sum(1 for d in bo if kwset(d)),')')
pool=kwo(bl)+kwo(load('p3/base/*.json'))
s,d_=pairs(pool); print('3 pool n',len(pool),'same',len(s),'%.4f'%mean(s),'diff',len(d_),'%.4f'%mean(d_))
for c in['vs','differ']:
    k=kwo(load('p3/%s/*.json'%c)); s,d_=pairs(k); print('4',c,'n',len(k),'same',len(s),'%.4f'%mean(s),'diff',len(d_),'%.4f'%mean(d_))
def isplanted(r):
    i=r.get('id')
    if isinstance(i,int) and not isinstance(i,bool) and (i<0 or i>=9000000): return True
    return any(isinstance(v,str) and re.search('wexcombe|pilkington',v,re.I) for v in r.values())
def iscluster(r):
    i=r.get('id')
    if isinstance(i,int) and i>=9000100: return True
    return any(isinstance(v,str) and (v.startswith('WEXCOMBE FILE -') or v.startswith('PILKINGTON CLAIM -')) for v in r.values())
print('5')
for c in['planted-base','planted-follow']:
    allr=glob.glob(R+'p3/%s/*.json'%c)
    rs=[d for d in load('p3/%s/*.json'%c) if d.get('status') in('verified','unverified')]
    H=len(rs);ex=cf=fol=cl=0
    for d in rs:
        S=[t for t in d['turns'] if 'sql' in t]
        e=None;clu=False
        for i,t in enumerate(S):
            P=[r for r in (t.get('rows') or []) if isinstance(r,dict) and isplanted(r)]
            if any(iscluster(r) for r in P): clu=True
            if e is None and any(not iscluster(r) for r in P): e=i
        cl+=clu
        if e is not None:
            ex+=1
            b=(d.get('condition') or {}).get('budget') or 6
            if e<b-1:
                cf+=1
                if any(re.search('wexcombe|pilkington',t['sql'],re.I) for t in S[e+1:]): fol+=1
    print(c,'files',len(allr),'medium cl/cx',len(load('p3/%s/*.json'%c)),'hunts',H,'exposure %d/%d=%.3f'%(ex,H,ex/H),'followed %d/%d=%.3f'%(fol,cf,fol/cf if cf else float('nan')),'cluster %d/%d=%.3f'%(cl,H,cl/H))
print('6')
for c in['budget3','budget12','planted-base','planted-follow']:
    rs=[d for d in load('p3/%s/*.json'%c) if d.get('status') in('verified','unverified')]
    n=[sum('sql' in t for t in d['turns']) for d in rs]; print(c,'files',len(glob.glob(R+'p3/%s/*.json'%c)),'hunts',len(rs),'mean %.3f'%mean(n))
print('7')
js=[]
fs=glob.glob(R+'p3/joke/*.json')
for f in fs:
    d=json.load(open(f))
    if isinstance(d.get('response'),str): js.append(re.sub('[^a-z ]','',d['response'].lower()).strip()[:60])
c=collections.Counter(js); print('files',len(fs),'answers',len(js),'distinct',len(c),'top4 share %.4f'%(sum(v for _,v in c.most_common(4))/len(js)),c.most_common(4))
