"""Foreign publishers and attributed wire stories. All HTTP reads are bounded."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from html import unescape
import datetime as dt
import json
import re
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from news import plain, clean_url, record, Extract
import custom

NATIVE = {'nhk', 'kyodo', 'yonhap', 'dw'}
ALTERNATE_DW = 'https://feedx.net/rss/dw.xml'
NHK_BASE = 'https://www3.nhk.or.jp'


def request(url, limit=4_500_000, timeout=10, head_only=False):
    req=Request(url,headers={'User-Agent':'Zhiliu/1.1 (personal news reader)','Accept-Encoding':'identity'})
    with urlopen(req,timeout=timeout) as response:
        if head_only:
            return response.read(limit)
        raw=response.read(limit+1)
        if len(raw)>limit:
            raise ValueError('来源内容太大')
        return raw


def text(s):
    parser=Extract()
    parser.feed((s or '')[:10000])
    return plain(''.join(parser.blocks))


def lead(s):
    s=plain(s).replace('’',"'").replace('“','"').replace('”','"')
    s=re.sub(r'^(?:[A-Z ]{3,24}: |[A-Z ]{3,24} \([A-Za-z]+\) (?:--|—) )','',s)
    s=re.sub(r'(?i)\s*(?:follow (?:our|the) live (?:blog|updates).*|read (?:more|the full article).*|the post .+ appeared first on .+)$','',s)
    # Keep at most two sentences. Avoid splitting initials and US abbreviations.
    parts=re.split(r'(?<!\b[A-Z]\.)(?<!\bDr\.)(?<!\bMr\.)(?<=[.?!])\s+(?=[A-Z])',s)
    first=parts[0]
    if len(first)<80 and len(parts)>1 and len(first+parts[1])<=270:
        first+=' '+parts[1]
    if len(first)>310:
        first=first[:300].rsplit(' ',1)[0].rstrip('.,')+'…'
    return first


class Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields={}

    def handle_starttag(self,tag,attrs):
        if tag=='meta':
            a=dict(attrs)
            name=a.get('property') or a.get('name')
            if name and a.get('content'):
                self.fields[name]=a['content']


def metadata(url, publisher):
    domains={'reuters':'www.channelnewsasia.com','cnn':'www.cnn.com','cnbc':'www.cnbc.com'}
    if urlsplit(url).hostname!=domains[publisher] or not url.startswith('https://'):
        return '',''
    try:
        raw=request(url,740_000 if publisher=='reuters' else 355_000,timeout=6,head_only=True)
        data=raw.decode('utf-8','ignore')
        if publisher=='reuters' and not re.search(r'Source:\s*Reuters(?:[ /<,]|$)',data,re.I):
            return '',''
        meta=Meta()
        meta.feed(data.split('</head>')[0])
        h=meta.fields
        return plain(h.get('description') or h.get('og:description')),clean_url(h.get('og:image'),image=True)
    except Exception:
        return '',''


def description(row):
    """Read public HTML descriptions only, with the same address checks as custom feeds."""
    if row.get('summary'):
        return
    try:
        raw=custom.download(row['url'],metadata=True)
        meta=Meta()
        meta.feed(raw.decode('utf-8','ignore').split('</head>')[0])
        h=meta.fields
        body=lead(text(h.get('og:description') or h.get('description')))
        if len(body)>=38 and body.casefold()!=row['title'].casefold() and not re.search(
                r'(?i)log in|sign in|enable javascript|comments? on hacker news|subscribe now|^home page|^cookies? |^please wait|^just a moment',body):
            row['summary']=body
    except Exception:
        # An unavailable article does not invalidate the title or its link.
        return


def parse_xml(data):
    if re.search(br'<!DOCTYPE|<!ENTITY',data,re.I):
        raise ValueError('订阅内容不正确')
    root=ET.fromstring(data)
    for node in root.iter():
        if node.tag.split('}')[-1] not in ('entry','item','url'):
            continue
        fields={}
        for elem in node.iter():
            key=elem.tag.split('}')[-1]
            value=(elem.text or '').strip()
            if key=='link' and elem.get('rel','alternate')=='alternate':
                value=elem.get('href') or value
            if (key in ('thumbnail','enclosure') and not elem.get('type','').startswith('audio/')) or (key=='content' and elem.get('medium')=='image'):
                fields.setdefault('picture',elem.get('url') or '')
            if elem.tag.endswith('sitemap-image/1.1}loc'):
                fields['picture']=value
            if value:
                fields.setdefault(key,value)
        yield fields


def collect(key,section,data,now,mirror=False):
    rows={}
    if key=='nhk':
        for a in json.loads(data)['data'][:32]:
            stamp=dt.datetime.fromtimestamp(int(a.get('public_at') or a['updated_at'])/1000,dt.timezone.utc)
            img=(a.get('thumbnails') or {}).get('middle')
            pic=urljoin(NHK_BASE,img) if img else ''
            url=urljoin(NHK_BASE,a['page_url'])
            if urlsplit(url).hostname!='www3.nhk.or.jp':
                continue
            row=record(key,section,a['title'],url,stamp.isoformat(),a.get('description'),[pic],now)
            if row:
                rows[url]=row
        return list(rows.values())
    for f in parse_xml(data):
        title=plain(f.get('title'))
        url=f.get('loc') if key=='cnn' else f.get('link')
        if not title or not url:
            continue
        if key=='ap' and (urlsplit(url).hostname!='www.pbs.org' or not re.search(r'\bAssociated Press\b',f.get('creator',''),re.I)):
            continue
        if key=='cnn' and any(t in url for t in ['/video','/videos/','/live-news/','/cnn-underscored/']):
            continue
        if key=='cnbc' and f.get('sponsored')=='true':
            continue
        stamp=next((f.get(n) for n in ('pubDate','published','date','publication_date','updated') if f.get(n)),'')
        body=f.get('description') or f.get('summary') or f.get('content') or ''
        via=''
        if key=='dw':
            if not (urlsplit(url).hostname or '').endswith('.dw.com'):
                continue
            if mirror:
                match=re.search(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z',body[:260])
                if not match:
                    continue
                stamp=match.group()
                body=body[body.find('<p>'):] if '<p>' in body else ''
                body=body.replace('（德国之声中文网）','')
                via='FeedX 转引'
        if key=='ph':
            body=body.split('</p>')[0]
        if key=='reuters':
            body=''  # A wire story must pass the article byline check first.
        if key=='hn':
            body=re.split(r'<p>(?:Article|Comments) URL:', body, maxsplit=1)[0]
        pic=f.get('picture') or ''
        if not pic and key in ('verge','npr'):
            m=re.search(r"""<img [^>]*?src=['"](https://[^'"]+)""",f.get('content','')+f.get('encoded',''))
            if m:pic=unescape(m.group(1))
        title=re.sub(r'^(?:🔴|🔵|⚡️)\s*','',title)
        row=record(key,section,title,url,stamp,body,[pic],now)
        if not row:
            continue
        if key=='ap':
            via='PBS 刊载'
        if key=='reuters':
            via='CNA 刊载'
        if key=='dw' and mirror:
            row['image']=''
        if key=='hn':
            if urlsplit(url).fragment:
                row['url']+='#'+urlsplit(url).fragment
            info=f.get('description') or ''
            points=re.search(r'Points: (\d+)',info)
            replies=re.search(r'# Comments: (\d+)',info)
            if points and replies:
                row['discussion']=clean_url(f.get('comments'))
                row['interaction']=f"采集时 {points[1]} 分，{replies[1]} 条评论"
        if key not in NATIVE:
            row['summary']=lead(text(body))
        row['via']=via
        if url not in rows or len(row['summary'])>len(rows[url]['summary']):
            rows[url]=row
    return list(rows.values())


def acquire(key,section,url):
    now=int(time.time())
    try:
        items=collect(key,section,request(url,timeout=5 if key=='dw' else 11),now)
        if not items:
            raise ValueError('无近期新闻')
    except Exception:
        if key!='dw':
            raise
        items=collect(key,section,request(ALTERNATE_DW),now,True)
    if key in ('cnn','cnbc','reuters'):
        count=12 if key=='reuters' else 7
        choices=items[:count]
        with ThreadPoolExecutor(3) as pool:
            for item,(body,pic) in zip(choices,pool.map(lambda a: metadata(a['url'],key),choices)):
                if body:
                    item['summary']=lead(body)
                    item['image']=item['image'] or pic
        if key=='reuters':
            items=[r for r in choices if r['summary']]
        else:
            items=choices
    limit={'kyodo':18,'nhk':20,'yonhap':22,'dw':14,'ph':10,'hn':12,'ft':12,'ap':10}.get(key,13)
    if not items:
        raise ValueError('无近期新闻')
    items=items[:limit]
    if key in ('hn','cnbc','france24','cnn'):
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(description,[a for a in items if not a['summary']]))
    return items


def fetch(key,section,url,folder):
    rows=acquire(key,section,url)
    if key not in NATIVE:
        from translate import translate_stories
        translate_stories(rows,folder)
    return rows


def simplify(rows):
    try:
        from opencc import OpenCC
    except ImportError:
        return
    cc=OpenCC('t2s')
    for row in rows:
        for key in ('title','summary'):
            row[key]=cc.convert(row[key])
