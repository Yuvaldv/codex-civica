import sys;sys.path.insert(0,'/home/user/cc-main/pipeline');sys.path.insert(0,'/tmp/claude-0/s/439987796249/scratchpad/pilot')
from am import txt
import re
for a in sys.argv[1:]:
    f,p,*k=a.split('@');L=[l for l in txt(f) if str(l[0]) in p.split(',')]
    if k:
        rx,n=k[0].split('#');n=int(n);i=next((i for i,l in enumerate(L) if re.search(rx,l[2]+l[3])),None)
        if i is None: print('###',f,p,'NOT FOUND',rx);continue
        L=L[max(0,i-1):i+n]
    print('###',f,p)
    for _,ind,t,ti in L:
        if (t or ti) and not re.search('^<sup>.*עמ|ס"ח הת.*עמ',t): print(f"{' '*max(0,ind//50)}{t}"+(f' [[{ti}]]' if ti else ''))
