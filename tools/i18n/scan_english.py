import re,sys,json,html,os,urllib.request,concurrent.futures as cf
APP=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','app')
U=sys.argv[1]; locs=sys.argv[2].split(',')
src=open(os.path.join(APP,'lib/i18n/messages.ts')).read()
en=src[src.index('export const EN'):src.index('} as const')]
vals=set(json.loads(m) for m in re.findall(r'^\s*\w+: ("(?:[^"\\]|\\.)*"),',en,re.M))
docs=json.load(open(os.path.join(APP,'data/search-index.json')))['docs']
sid=next(d['id'] for d in docs if d.get('shipsTo') and d.get('category'))
pages=['/','/shops','/shop/'+sid,'/search?q=coffee','/countries','/country/us','/guides','/guide/travel-lightning','/discover','/gift-cards','/developers','/report','/submit','/verified','/nope-404']
# english fragments: split placeholders, keep pieces >= 2 words
frags=set()
for v in vals:
    for p in re.split(r'\{\w+\}',v):
        p=p.strip(' .,:—–“”"')
        if len(p.split())>=2 and len(p)>=8: frags.add(p)
for w in ['Ships to','Visit shop','Back to','Recently added','Sells','Report a problem','Worldwide','Loading','Search','Category','Country']: frags.add(w)
def get(path,loc):
    r=urllib.request.Request(U+path,headers={'Accept-Language':loc,'User-Agent':'i18n-check'})
    try: return urllib.request.urlopen(r,timeout=60).read().decode()
    except Exception as e: return getattr(e,'read',lambda:b'')().decode() if hasattr(e,'read') else ''
def text(h):
    h=re.sub(r'<script.*?</script>|<style.*?</style>','',h,flags=re.S)
    t=re.sub(r'<[^>]+>','\n',h); return html.unescape(t)
def meta(h):
    return ' | '.join(html.unescape(x) for x in re.findall(r'<(?:title)>(.*?)</title>|content="([^"]*)"',h) for x in (x if isinstance(x,str) else ' '.join(x),))
res={}
def job(a):
    loc,p=a; h=get(p,loc); t=text(h)+'\n'+' '.join(' '.join(m) for m in re.findall(r'<title>(.*?)</title>|name="description" content="([^"]*)"',h))
    hits=sorted(f for f in frags if re.search(r'(?<![\w])'+re.escape(f)+r'(?![\w])',t))
    return loc,p,len(h),hits
with cf.ThreadPoolExecutor(8) as ex:
    for loc,p,n,hits in ex.map(job,[(l,p) for l in locs for p in pages]):
        print(loc,p,n,hits)
