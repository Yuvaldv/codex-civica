import sys,json,re,pickle,os,time
sys.path.insert(0,'/home/user/cc-main/pipeline')
from israel import treaties as T,scanned
from multiprocessing import get_context
from concurrent.futures import ProcessPoolExecutor
P='/tmp/claude-0/s/439987796249/scratchpad/qa/';t0=time.time()
if not os.path.exists(P+'listed.pkl'):
    E=json.loads((T.CACHE_DIR/'list.json').read_text());rows=T.index(T.CACHE_DIR/'files'/f'{T.INDEX}__0.pdf')
    pickle.dump([T.describe(e,rows) for e in E if e['Data'].get('file') and e['UrlName']!=T.INDEX and 'ימת מונחים' not in e['Data']['nameamana']],open(P+'listed.pkl','wb'))
L=pickle.load(open(P+'listed.pkl','rb'));L=[t for t in L if (p:=T.PAGES_DIR/f"{t['id']}.md").exists() and scanned.MARK in p.read_text()[:3000]]
step=int(sys.argv[2]) if len(sys.argv)>2 else 1;L=L[::step];scanned.vocabulary()
o=P+sys.argv[1]+'/';os.makedirs(o,exist_ok=True);bad=0
with ProcessPoolExecutor(4,mp_context=get_context('fork')) as e:
    for t,(pg,why) in zip(L,e.map(T.convert_scan,L,chunksize=2)):
        if pg:open(o+t['id']+'.md','w').write(pg)
        else:bad+=1;print('LOST',t['id'],why)
print(len(L),'lost',bad,time.time()-t0)
