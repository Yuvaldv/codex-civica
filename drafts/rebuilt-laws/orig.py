import sys,json,re,difflib;sys.path.insert(0,'/home/user/cc-main/pipeline')
from israel import digital,booklet
D='/tmp/claude-0/s/439987796249/scratchpad/pilot/'
P=json.load(open(D+'p.json'))
KEY={'2073919':'חוק עידוד מעורבות','2002318':'חוק תשלומים לחיילים','2001402':'חוק שירות הקבע','2000755':'חוק למניעת אלימות','2000094':'חוק איסור קבלת','2000511':'חוק הצבת מכשירי','2002364':'חוק תגמול לנושאי','2000585':'חוק השאלת נכסי','2000209':'חוק הגבלת משקל','2001415':'חוק שירותי רווחה','2078364':'חוק איסור צריכת','2001126':'חוק סיוע לקטינים','2000332':'חוק המאבק בתופעת','2000343':'חוק המועצה הישראלית','2000650':'חוק חובת גילוי','2075529':'חוק עידוד תרומות','2000131':'חוק בתי דין דתיים','2073979':'תכשיר אפינפרין','2000631':'חוק ועדת שמיטה','2000285':'חוק הזכות לעבודה'}
def make(i):
    ps=digital.pages(D+'pdf/'+P[i][0].rsplit('/',1)[1]);rows=digital.paragraphs(ps)
    ok=[k for k,r in enumerate(rows) if KEY[i] in r['text'] and r['centred'] and not re.search(r'\.\.\.|¸|\. \. ',r['text'])]
    s=ok[-1] if rows[ok[0]]['page']==1 and len(ps)>1 else ok[0]
    nxt=next((r for r in rows[s+3:] if r['centred'] and re.match(r'(חוק|תיקון טעות|תיקוני טעות|הודעת המערכת|פקודת|חוק-)',r['text'])),None)
    out=digital.body(ps,KEY[i],nxt['text'] if nxt else None,rows[s]['page'])
    open(D+i+'.md','w').write(out);return i,len(ps),rows[s]['page'],nxt and nxt['text'][:50],len(out)
norm=lambda s:re.findall(r'[א-ת]+|\d+',re.sub(r"[\"'׳״”“’`]",'',re.sub(r'<[^>]*>','',s)))
if __name__=='__main__':
    for i in P:
        try: print(*make(i),sep=' | ')
        except Exception as e: print(i,'ERR',repr(e))
