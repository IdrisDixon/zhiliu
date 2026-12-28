"""Bounded feed parsing and source-based extracts. No browser, model or account required."""
import datetime as dt
import email.utils
import hashlib
import html
from html.parser import HTMLParser
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

CST = dt.timezone(dt.timedelta(hours=8))
DAY = 86400


def day(ts):
    return dt.datetime.fromtimestamp(ts, CST).date().isoformat()


def date_value(value):
    if not value:
        return 0
    try:
        when = dt.datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value.strip())
        except (TypeError, ValueError, OverflowError):
            return 0
    if not when.tzinfo:
        when = when.replace(tzinfo=CST)
    return int(when.timestamp())


def clean_url(s, base='', image=False):
    if not s or not s.strip():
        return ''
    try:
        parts = urllib.parse.urlsplit(urllib.parse.urljoin(base, html.unescape(s).strip()))
        if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
            return ''
        if image and parts.scheme != 'https':
            return ''
        query = parts.query
        if not image:
            query = '&'.join(k for k in query.split('&') if not k.lower().startswith(('utm_', 'spm=', 'fbclid=')))
        return urllib.parse.urlunsplit(parts._replace(fragment='', query=query))
    except ValueError:
        return ''


class Extract(HTMLParser):
    def __init__(self):
        super().__init__()
        self.blocks = []
        self.pictures = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript', 'iframe'):
            self.skip += 1
        elif tag == 'img':
            attr = dict(attrs)
            self.pictures.append(attr.get('data-src') or attr.get('src'))
        elif tag in ('p', 'div', 'br', 'li', 'h2', 'h3', 'figure'):
            self.blocks.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript', 'iframe'):
            self.skip = max(0, self.skip - 1)
        elif tag in ('p', 'div', 'li', 'h2', 'h3', 'figure'):
            self.blocks.append('\n')

    def handle_data(self, s):
        if not self.skip:
            self.blocks.append(s)


def plain(s):
    return ' '.join(html.unescape(s or '').replace('\u200b', '').split())


def identity(title):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', title).lower())


def digest(text, title):
    """Pick a complete informative lead and, when short, the next sentence."""
    text = re.sub(r'(#欢迎关注爱范儿|查看全文|阅读原文|点击查看原文).*', '', text)
    parts = []
    for p in text.splitlines():
        p = plain(p)
        if not p or p.startswith(('本文来自', '本文作者', '本文转自', '编辑丨', '作者丨', '来源：', '题图', '▲', '头图', '本文经', '责任编辑', '广告声明')):
            continue
        p = re.sub(r'^(?:IT之家\s*\d+\s*月\s*\d+\s*日(?:消息|讯)[，,： ]*|(?:中新[网社]|新华社)[^电。]{0,26}日电\s*(?:[（(][^()（）]{0,35}[）)]\s*)?)', '', p)
        if not p or len(p) < 9 or identity(p) == identity(title):
            continue
        parts.extend(re.split(r'(?<=[。！？])(?=[^”’」』])|(?<=[。！？]”)(?=.)', p))
        if sum(map(len, parts)) > 190:
            break
    if not parts:
        return ''
    summary = parts[0]
    if len(summary) < 55 and len(parts) >= 2 and len(summary + parts[1]) <= 155:
        summary += ('' if summary.endswith(('。', '！', '？', '”')) else ' ') + parts[1]
    if len(summary) > 168:
        cut = max(summary.rfind(c, 93, 166) for c in '，、；。 ')
        summary = summary[:cut if cut >= 0 else 165].rstrip() + '…'
    return summary


def record(source, section, title, url, date, body, pics, now):
    title = re.sub(r'^(?:视频|图集)[丨｜|]\s*', '', plain(title))
    url, ts = clean_url(url), date_value(date)
    if not url or len(title) < 4 or not now - DAY * 30 <= ts <= now + 300:
        return
    extract = Extract()
    extract.feed((body or '')[:24000])
    extract.close()
    summary = digest(''.join(extract.blocks), title)
    image = ''
    for token in pics + extract.pictures:
        candidate = clean_url(token, url, True)
        if candidate and not re.search(r'(?:/avatar|rss_logo|/logo\.|/icon\.|\.gif\b|/emoji/)', candidate, re.I):
            image = candidate
            break
    if source == 'it' and re.search('券后|补贴价|好价|京东|天猫|限时免费|降至|立减|领券|拼多多', title):
        return
    return dict(id=hashlib.sha256(url.encode()).hexdigest()[:20], source=source, section=section,
                title=title[:270], url=url, ts=ts, summary=summary, image=image)


def parse(data, source, section, kind='rss', now=None):
    now = int(now or time.time())
    if kind == 'cctv':
        wrapper = data.decode('utf-8-sig').strip()
        # Parse the JSON argument, never execute a feed's JavaScript.
        payload = json.loads(wrapper[wrapper.index('(') + 1:wrapper.rindex(')')])
        records = [record(source, section, a['title'], a['url'], a['focus_date'],
                          a.get('brief'), [a.get('image')], now) for a in payload['data']['list'][:100]]
    else:
        if re.search(br'<!DOCTYPE|<!ENTITY', data, re.I):
            raise ValueError('不是可用的订阅源')
        root = ET.fromstring(data)
        records = []
        for item in [e for e in root.iter() if e.tag.rsplit('}', 1)[-1] in ('item', 'entry')][:120]:
            fields, pics = {}, []
            for c in item:
                name = c.tag.rsplit('}', 1)[-1]
                value = ''.join(c.itertext()).strip()
                if name in ('thumbnail', 'image') or (name in ('enclosure', 'content') and (c.get('type','').startswith('image/') or c.get('medium')=='image')):
                    pics.append(c.get('url') or value)
                if name == 'link' and c.get('rel', 'alternate') == 'alternate':
                    value = c.get('href') or value
                if value:
                    fields.setdefault(name, value)
            def pick(*keys):
                return next((fields[key] for key in keys if key in fields), '')
            body = pick('summary', 'description', 'content', 'encoded')
            if source == 'tmt':
                pics.extend(re.findall(r'<img [^>]*?src="(https://[^"]+)"', pick('encoded'))[:2])
            r = record(source, section, pick('title'), pick('link', 'guid'),
                       pick('pubDate', 'published', 'date', 'updated'), body, pics, now)
            if r:
                records.append(r)
    valid = [r for r in records if r]
    if not valid:
        raise ValueError('无近 30 天有效条目')
    return valid


def fetch(key, section, url, kind):
    req = urllib.request.Request(url, headers={'User-Agent':'Zhiliu/1.0 (Personal RSS Reader)', 'Accept-Encoding':'identity'})
    with urllib.request.urlopen(req, timeout=10) as r:
        data = r.read(5_000_001)
        if len(data) > 5_000_000:
            raise ValueError('订阅源超过 5 MB')
    return parse(data, key, section, kind)


def group(items):
    """Merge exact and highly similar headlines, retain every original attribution."""
    output, norms, postings, grams, exact = [], [], {}, [], {}
    for it in items:
        n = identity(it['title'])
        if not n:
            continue
        tokens = {n[i:i+3] for i in range(len(n)-2)}
        pos = exact.get(n)
        if pos is None and len(n) >= 11:
            candidates = set()
            for t in tokens:
                candidates.update(postings.get(t, ()))
            numbers = re.findall(r'\d+', n)
            for i in sorted(candidates):
                if abs(it['ts'] - output[i]['ts']) > 36 * 3600:
                    continue
                if abs(len(norms[i])-len(n)) > .33*max(len(norms[i]),len(n)):
                    continue
                if len(tokens & grams[i]) * 2 < .74 * (len(tokens)+len(grams[i])):
                    continue
                if numbers == re.findall(r'\d+', norms[i]):
                    pos = i
                    break
        if pos is None:
            pos = len(output)
            output.append(dict(it, more=[]))
            grams.append(tokens)
            norms.append(n)
            for t in tokens:
                postings.setdefault(t, []).append(pos)
        else:
            lead = output[pos]
            if (bool(it['summary']),bool(it['image'])) > (bool(lead['summary']), bool(lead['image'])):
                output[pos] = dict(it, more=[{k:v for k,v in lead.items() if k!='more'}]+lead['more'])
            else:
                lead['more'].append(it)
        exact[n] = pos
    return output
