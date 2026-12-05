import json,sys,re
sys.path.insert(0,'tools')
from digest import load, auto_terms
order=json.load(open('data/index_order.json'))
for a in sys.argv[1:]:
    i=int(a); c=load(order[i]) or {}
    h=c.get('home') or {}
    rd=(c.get('reader') or {}).get('text','')
    print(f"#{i} {c.get('name','')} | {h.get('title','')[:80]} | {h.get('meta','')[:150]}")
    print('   T:', '; '.join(t[:40] for t in auto_terms(c)[:25])[:420])
    if rd: print('   R:', re.sub(r'\s+',' ',rd)[:300])
