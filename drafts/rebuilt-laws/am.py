import sys,json,re,io,contextlib;sys.path.insert(0,'/home/user/cc-main/pipeline')
from israel import digital,booklet
D='/tmp/claude-0/s/439987796249/scratchpad/pilot/'
def txt(f):
    o=[]
    for b in booklet.read(digital.pages(D+'pdf/'+f+'.pdf')):
        o.append((b['page'],b['indent'],b['text'],b.get('title','')or b.get('stray','')))
    return o
def show(f,key=None,n=45,back=2,pages=None):
    L=txt(f);print('#####',f,key or '')
    if key:
        hits=[i for i,l in enumerate(L) if re.search(key,l[2]) and l[0]>1]
        i=hits[0] if hits else None
        if i is None: print('NOT FOUND');return
        L=L[max(0,i-back):i+n]
    for p,ind,t,ti in L:
        if t or ti: print(f"{p} {'  '*max(0,ind//100)}{t}"+(f'  [[{ti}]]' if ti else ''))
if __name__=='__main__':
    for a in sys.argv[1:]:
        f,_,k=a.partition('@');k,_,n=k.partition('#');show(f,k or None,int(n or 45))
