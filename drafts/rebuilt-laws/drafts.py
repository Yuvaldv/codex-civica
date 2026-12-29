import sys,json,re;sys.path.insert(0,'/home/user/cc-main/pipeline')
from israel import digital,booklet
D='/tmp/claude-0/s/439987796249/scratchpad/pilot/'
P=json.load(open(D+'p.json'))
def one(i):
    ps=digital.pages(D+'pdf/'+P[i][0].rsplit('/',1)[1])
    with open(D+i+'.lines','w') as f:
        so=sys.stdout;sys.stdout=f;booklet.draft_of(ps);sys.stdout=so
    return i,len(ps)
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor() as e: print(list(e.map(one,P)))
