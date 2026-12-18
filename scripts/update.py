"""Create a static, source-attributed reading feed. No third-party model or private input."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'scripts/sources.json'
OUTPUT = ROOT / 'site/data/feed.json'
SEED = ROOT / 'scripts/editorial.json'
UTC = timezone.utc
SIGNAL = re.compile(r'\b(?:breaking changes?|deprecated?|deprecation|retir(?:e|ing|ement)|required|security (?:update|advisory)|end.of.life|cutoff|migration)\b', re.I)
AI = re.compile(r'\b(ai|llms?|agentic|agents?|inference|openai|anthropic|gpt|claude|gemini|mcp|model|models|evals?)\b', re.I)
ENGINEERING = re.compile(r'\b(react|next\.js|typescript|python|cloudflare|shopify|databases?|javascript|programming|compiler|framework|developer|browser|webassembly|api|copilot|codex|infrastructure|sqlite|postgres)\b',re.I)
RELEASE = re.compile(r'\b(introduc(?:e|es|ing)|releas(?:e|es|ed|ing)|launch(?:es|ed)?|available|ships?|version|(?:v|\d)\d*\.\d+)\b', re.I)
NOISE = re.compile(r'\b(sponsored|webinar|register now|careers?|hiring|fundraising|giveaway|merchandise|nightly|canary|insider build)\b', re.I)

class Plain(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fragments = []
        self.ignore = 0
    def handle_starttag(self, tag, attrs):
        if tag in ('style','script'): self.ignore += 1
    def handle_endtag(self, tag):
        if tag in ('style','script'): self.ignore = max(0,self.ignore-1)
    def handle_data(self, data):
        if not self.ignore: self.fragments.append(data)

def clean(value):
    parser = Plain()
    parser.feed(str(value or ''))
    return ' '.join(' '.join(parser.fragments).split())

def link(value):
    u = urlsplit(str(value or '').strip())
    if u.scheme != 'https' or not u.hostname or u.username or u.password: return ''
    pairs = [(k,v) for k,v in parse_qsl(u.query) if not k.lower().startswith('utm_') and k.lower() not in ('ref','trk','fbclid','gclid')]
    path=u.path.rstrip('/') or '/'
    host=u.netloc.lower()
    if host=='shopify.dev' and re.fullmatch(r'/changelog/[^/]+',path) and path!='/changelog/feed.xml':
        path=path.replace('/changelog/','/changelog/posts/',1)
    if host in ('blog.github.com','github.blog'): host='github.blog'
    return urlunsplit((u.scheme,host,path,urlencode(sorted(pairs)),''))

def dated(value):
    try: d = datetime.fromisoformat(value.replace('Z','+00:00'))
    except (ValueError, AttributeError):
        try: d=parsedate_to_datetime(value)
        except (ValueError, TypeError, AttributeError):
            try: d=datetime.strptime(value,'%b %d, %Y')
            except (ValueError,TypeError): return None
    if d is None: return None
    return (d if d.tzinfo else d.replace(tzinfo=UTC)).astimezone(UTC)

def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'SignalDesk/1.0 (daily feed reader)','Accept':'*/*'}),timeout=12) as resp:
        data=resp.read(3_000_001)
    if len(data)>3_000_000: raise ValueError('Response too big')
    return data

def summarize(title, desc, cfg, kind):
    t=title.rstrip('. !')
    topic=cfg['topic']
    if cfg['name']=='Hacker News':
        return f"The Hacker News community is discussing this story. Open the original for evidence and the comments for practitioner reactions."
    if re.fullmatch(r'v?\d+(?:\.\d+){1,3}(?:[-.][\w.]+)?', t):
        return f"{cfg['name']} published version {t.lstrip('v')}. Open the release notes for fixes, compatibility and upgrade details."
    if kind=='Action required':
        return f"{cfg['name']} flagged a change that may affect existing users or integrations. Check the source for the affected versions, scope and dates."
    if kind=='Release':
        return f"{cfg['name']} published a product or platform update. Check the announcement for availability, prerequisites and what actually shipped."
    if topic=='Research':
        return f"{cfg['name']} published a technical read. The original contains the research details and any linked code, datasets or experiments."
    if topic=='Shopify':
        return "Shopify updated its developer guidance. Check the changelog for the API surface, affected versions and rollout details."
    return f"{cfg['name']} published a technical update. Open the original for the details."

def entry(title,desc,url,published,cfg,now,discussion='',points=0):
    title=clean(title)[:230]
    url=link(url)
    if not (title and url and published) or not now-timedelta(days=210)<=published<=now+timedelta(days=1): return None
    if NOISE.search(title) and not SIGNAL.search(title): return None
    if '/releases/tag/' in url and re.search(r'[-.](alpha|beta|canary|nightly|rc)[.\d-]*$',url,re.I): return None
    desc=clean(desc)[:3000]
    topic=cfg['topic']
    if cfg.get('provider')=='hn':
        if not (AI.search(title) or ENGINEERING.search(title)): return None
        topic='AI models' if AI.search(title) else 'Dev tools'
        kind='Discussion'
    else:
        if cfg['name'] in ('GitHub Changelog','Cloudflare') and not (AI.search(title) or ENGINEERING.search(title) or SIGNAL.search(title)):
            return None
        kind='Action required' if SIGNAL.search(title) else 'Release' if RELEASE.search(title) or '/releases/tag/' in url else 'Deep read'
    score=cfg['weight']+{'Action required':8,'Release':4,'Deep read':2,'Discussion':min(7,int(points)//40)}[kind]
    score+=int(bool(AI.search(title)))+int(bool(ENGINEERING.search(title)))
    tokens=desc.split()
    excerpt=(' '.join(tokens[:20])[:190].rstrip(' ,;:')+'…') if len(tokens)>20 else desc[:190]
    if excerpt.casefold().rstrip('.')==title.casefold().rstrip('.'): excerpt=''
    display_title=f"{cfg['name']} {title}" if re.match(r'^v?\d+\.\d+',title) and '/releases/tag/' in url else title
    return dict(id=sha256(url.encode()).hexdigest()[:16],title=display_title,url=url,
        published=published.isoformat(),source=cfg['name'],topic=topic,kind=kind,score=score,
        summary=summarize(title,desc,cfg,kind),excerpt=excerpt,discussion=link(discussion),origin='automatic')

def from_xml(raw,cfg,now):
    root=ElementTree.fromstring(raw)
    if root.tag.split('}')[-1].lower() not in ('rss','feed','rdf'): raise ValueError('Not a feed')
    result=[]
    for n in root.findall('.//{*}item')[:45]+root.findall('.//{*}entry')[:45]:
        def first(*names):
            return next((str(v) for name in names if (v:=n.findtext('{*}'+name))), '')
        href=first('link')
        if not href.strip():
            href=next((k.get('href','') for k in n.findall('{*}link') if k.get('rel','alternate')=='alternate' and k.get('href')), '')
        item=entry(first('title'),first('description','summary','encoded','content'),urljoin(cfg['home'],href.strip()) if href.strip() else '',
                   dated(first('published','pubDate','date','updated')),cfg,now)
        if item: result.append(item)
    return result

def from_anthropic(raw,cfg,now):
    # Only use explicitly dated JSON-LD or Next.js article objects; never fabricate dates from page structure.
    page=raw.decode('utf-8',errors='replace')
    rows=[]
    def walk(value):
        if isinstance(value,dict):
            title=value.get('headline') or value.get('title')
            slug=value.get('slug')
            href=value.get('url') or value.get('href') or value.get('linkedUrl') or (('/news/'+slug) if isinstance(slug,str) and re.fullmatch(r'[a-z0-9-]+',slug) else '')
            date=value.get('datePublished') or value.get('publishedOn') or value.get('publishedAt') or value.get('date')
            if isinstance(title,str) and isinstance(href,str) and isinstance(date,str):
                url=urljoin(cfg['home'],href)
                u=urlsplit(url)
                if u.hostname in ('www.anthropic.com','anthropic.com') and u.path.startswith('/news/'):
                    row=entry(title,value.get('description',''),url,dated(date),cfg,now)
                    if row: rows.append(row)
            for v in value.values(): walk(v)
        elif isinstance(value,list):
            for v in value: walk(v)
    for match in re.finditer(r'<script\b[^>]*(?:application/ld\+json|application/json)[^>]*>(.*?)</script>',page,re.S|re.I):
        try: walk(json.loads(match.group(1)))
        except (ValueError,RecursionError): continue
    if not rows:
        # Anthropic's rendered story cards expose title, description and publication date.
        pattern = r'<div[^>]*class="[^"]*_details-meta"[^>]*>\s*<div>([^<]+)</div>.*?</div>\s*<a[^>]*href="(/news/[a-z0-9-]+)"[^>]*>\s*<h3[^>]*>(.*?)</h3>\s*</a>\s*<a[^>]*>\s*<p[^>]*>(.*?)</p>'
        for stamp,href,title,description in re.findall(pattern,page,re.S|re.I)[:45]:
            row=entry(title,description,urljoin(cfg['home'],href),dated(clean(stamp)),cfg,now)
            if row: rows.append(row)
    if not rows: raise ValueError('No dated article metadata in fallback page')
    return rows

def run_source(cfg,now):
    try:
        if cfg.get('provider')=='hn':
            since=int((now-timedelta(days=5)).timestamp())
            raw=json.loads(fetch(f'https://hn.algolia.com/api/v1/search?tags=story&numericFilters=points%3E99,created_at_i%3E{since}&hitsPerPage=100'))
            rows=[]
            for v in raw['hits']:
                thread='https://news.ycombinator.com/item?id='+str(v['objectID'])
                item=entry(v.get('title'),'',v.get('url') or thread,dated(v.get('created_at')),cfg,now,thread,v.get('points') or 0)
                if item: rows.append(item)
        else:
            try: rows=from_xml(fetch(cfg['feed']),cfg,now)
            except Exception:
                if not cfg.get('fallbackPage'): raise
                rows=from_anthropic(fetch(cfg['fallbackPage']),cfg,now)
        return cfg,'ok',rows
    except Exception as e:
        print(f"{cfg['name']}: {type(e).__name__}: {str(e)[:180]}")
        return cfg,'unavailable',[]

def merge(ed, prior, fetched, now):
    stories={}
    aliases={}
    for row in ed:
        if row.get('origin')=='editorial' and link(row['url']):
            aliases.update({link(x):link(row['url']) for x in row.get('aliases',[]) if link(x)})
    cutoff=now-timedelta(days=210)
    for s in [*prior,*fetched,*ed]:
        url=link(s['url'])
        url=aliases.get(url,url)
        if '/releases/tag/' in url and re.search(r'[-.](alpha|beta|canary|nightly|rc)(?:[.-]|\d|$)',url,re.I): continue
        dt=dated(s['published'])
        if not url or not dt or dt<cutoff: continue
        previous=stories.get(url,{})
        if previous.get('origin')=='editorial' and s.get('origin')!='editorial': winner=previous
        elif previous and s['kind']=='Discussion' and previous['kind']!='Discussion': winner=previous
        else: winner=s
        item={**winner,'url':url,'id':sha256(url.encode()).hexdigest()[:16],'published':dt.isoformat() if winner is s else winner['published']}
        if previous.get('discussion') or s.get('discussion'):
            item['discussion']=previous.get('discussion') or s['discussion']
        stories[url]=item
    ordered=[]
    titles=set()
    for s in sorted(stories.values(), key=lambda s:(s['origin']=='editorial',s['kind']!='Discussion',s['published']),reverse=True):
        fingerprint=re.sub(r'[^a-z0-9]+','',s['title'].casefold())
        if len(fingerprint)>=24 and fingerprint in titles: continue
        titles.add(fingerprint)
        ordered.append(s)
    ordered=sorted(ordered,key=lambda s:s['published'],reverse=True)[:700]
    chosen={}
    grouped={}
    for s in sorted(ordered,key=lambda s:(s['score'],s['published']),reverse=True):
        if len(chosen)>=16: break
        if s.get('origin')!='editorial' or dated(s['published'])<now-timedelta(days=8) or s['score']<6: continue
        topic=s['topic']
        if grouped.get(topic,0)>=5: continue
        if s['kind']=='Discussion' and sum(x=='Discussion' for x in chosen.values())>=3: continue
        chosen[s['id']]=s['kind']
        grouped[topic]=grouped.get(topic,0)+1
    return [{**s,'brief':s['id'] in chosen} for s in ordered]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--seed-only',action='store_true')
    parser.add_argument('--output',type=Path,default=OUTPUT)
    args=parser.parse_args()
    now=datetime.now(UTC)
    configs=json.loads(CONFIG.read_text())
    ed=json.loads(SEED.read_text())
    prior=json.loads(args.output.read_text()) if args.output.exists() else {'stories':[]}
    if args.seed_only:
        sources=[dict(name=c['name'],home=c['home'],status='pending') for c in configs]
        stories=merge(ed,[],[],now)
        checked=None
    else:
        with ThreadPoolExecutor(max_workers=12) as pool:
            reports=list(pool.map(lambda c:run_source(c,now),configs))
        sources=[dict(name=c['name'],home=c['home'],status=status,count=len(results)) for c,status,results in reports]
        if not any(s['status']=='ok' for s in sources): raise SystemExit('Every source failed; previous edition preserved.')
        stories=merge(ed,prior['stories'],[item for _,_,results in reports for item in results],now)
        checked=now.isoformat(timespec='seconds')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    draft=args.output.with_suffix('.tmp')
    draft.write_text(json.dumps(dict(checkedAt=checked,sources=sources,stories=stories),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    draft.replace(args.output)
    print(f"{len(stories)} stories; {sum(s['status']=='ok' for s in sources)} feeds checked")
if __name__=='__main__': main()
