import sys,json,difflib;sys.path.insert(0,'/tmp/claude-0/s/439987796249/scratchpad/pilot');from orig import *
from common import law_model
def wiki(i,sig=False):
    l=law_model.load(__import__('pathlib').Path(f'/home/user/cc-main/data/laws/israel/{i}.json'))
    out=[]
    def fl(rs): return ''.join('' if r.kind in('note',) else fl(r.runs) if r.runs else (r.text or '') for r in rs)
    def w(ns):
        for n in ns:
            if n.number: out.append(n.number)
            out.append(fl(n.title)); out.append(fl(n.runs))
            for row in n.rows:
                for c in row: out.append(fl(c))
            w(n.children)
    w(l.body); return norm('\n'.join(out))
def diff(a,b,ctx=4):
    for t,i1,i2,j1,j2 in difflib.SequenceMatcher(None,a,b,autojunk=False).get_opcodes():
        if t!='equal': yield ' '.join(a[max(0,i1-ctx):i1]),' '.join(a[i1:i2]),' '.join(b[j1:j2])
if __name__=='__main__':
    for i in sys.argv[1:] or P:
        a=norm(open(D+i+'.md').read());b=wiki(i)
        d=list(diff(a,b));print('=====',i,len(a),len(b),len(d))
        for c,x,y in d: print(f'  …{c} [{x[:160]}] → [{y[:160]}]')
