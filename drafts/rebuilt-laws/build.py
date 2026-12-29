"""Apply steps to a draft, then compare with the site's text."""
import sys,re;sys.path.insert(0,'/tmp/claude-0/s/439987796249/scratchpad/pilot')
from ops2 import OPS,A
from cmp import *
def split(t):
    parts=re.split(r'(?m)^(?=## )',t);out=[]
    for p in parts:
        m=re.match(r'## (\S+?)\\\.',p);out.append([m[1] if m else ('תוספת' if p.startswith('## תוספת') or (out and out[-1][0]=='תוספת') else ''),p.rstrip('\n')])
    return out
def build(i):
    S=split(open(D+i+'.md').read());bad=[]
    if i=='2000511':  # the schedule was set as one paragraph
        for s in S: s[1]=re.sub(r' אהוד אולמרט.*','',s[1],flags=re.S)
    for by,sec,old,new in OPS[i]:
        sec,_,sub=sec.partition('/')
        hits=[s for s in S if s[0]==sec or sec=='*']
        if not hits: bad.append((by,sec,'NO SECTION'));continue
        k=S.index(hits[-1]);s=S[k];n=1
        if sec=='*':
            for x in S:x[1]=x[1].replace(old[4:],new)
        elif old=='++': 
            for x in reversed(split(new)[1:] if new.startswith('## ') and not split(new)[0][1] else split(new)): S.insert(k+1,x)
        elif old=='+': s[1]+='\n'+new
        elif old=='--': S.pop(k)
        elif old=='=': s[1]=new
        elif old=='@end': s[1]=re.sub(r'[.;]$','',s[1])+' '+new+'.' if not sub else s[1].replace(re.search(rf'(?m)^- \*\*\({sub}\)\*\* .*$',s[1])[0],re.sub(r'[.;]$','',re.search(rf'(?m)^- \*\*\({sub}\)\*\* .*$',s[1])[0])+' '+new+'.')
        elif old.startswith('@from '):
            a,b=old[6:].split(' @to ');x=s[1].count(a);p=s[1].find(a)
            q=len(s[1]) if b=='$' else s[1].find(b,p)+len(b)
            if x<1 or q<p:n=0
            else:s[1]=s[1][:p]+new+s[1][q:]
        elif old.startswith('@def '): s[1],n=re.subn(r'(?m)^- '+re.escape(old[5:])+' .*\n','',s[1])
        elif old.startswith('@afterdef '):s[1],n=re.subn(r'(?m)^(- '+re.escape(old[10:])+r' .*)$',lambda m:m[1]+'\n'+new,s[1])
        elif old.startswith('@sub '):s[1],n=re.subn(rf'(?m)^- \*\*\({old[5:]}\)\*\* .*\n?','',s[1])
        elif old.startswith('@mark'): pass
        elif old.startswith('@'): 
            if old.startswith(A):
                n=s[1].count(old[4:]);s[1]=s[1].replace(old[4:],new);n=1 if n else 0
            elif old=='@item6':pass
            else:n=0
        else:
            n=s[1].count(old)
            if sub=='title' : h,_,r=s[1].partition('\n');n=h.count(old);s[1]=h.replace(old,new)+'\n'+r
            elif sub:
                L=s[1].split('\n');idx=[q for q,l in enumerate(L) if l.startswith(f'- **({sub})**')];n=L[idx[0]].count(old) if idx else 0
                if idx:L[idx[0]]=L[idx[0]].replace(old,new);s[1]='\n'.join(L)
            else:s[1]=s[1].replace(old,new)
        if n!=1: bad.append((by,sec,old[:50],n))
    return '\n\n'.join(s[1] for s in S),bad
if __name__=='__main__':
    tot=0
    for i in sys.argv[1:] or P:
        t,bad=build(i);open(D+'built-'+i+'.md','w').write(t)
        d=list(diff(norm(t),wiki(i)));tot+=len(d);print('=====',i,len(d),'|',*bad)
        for c,x,y in d: print(f'  …{c} [{x[:150]}] → [{y[:150]}]')
    print(tot)
