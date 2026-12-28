"""SQLite cache. Each request owns its connection. Failed sources keep their last good data."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import json
import custom
import world
import hashlib
from urllib.parse import urlsplit
from pathlib import Path
import sqlite3
import threading
import time
from urllib.error import HTTPError

from news import fetch, day, group, DAY

ROOT = Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / 'sources.json').read_text())
SCHEMA = '''
CREATE TABLE IF NOT EXISTS additions(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL,url TEXT NOT NULL, hidden INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS stories(
 id TEXT PRIMARY KEY,source TEXT NOT NULL,section TEXT NOT NULL,
 title TEXT NOT NULL,url TEXT NOT NULL,ts INTEGER NOT NULL,summary TEXT NOT NULL,image TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS published ON stories(ts DESC);
CREATE TABLE IF NOT EXISTS favorites(id TEXT PRIMARY KEY,saved INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS disabled(source TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS history(
 source TEXT,section TEXT,checked INTEGER,success INTEGER,error TEXT,n INTEGER,PRIMARY KEY(source,section)
);
'''
EXTRAS=('original','originalText','via','interaction','discussion','headlineOnly')
COLUMNS=('id','source','section','title','url','ts','summary','image')+EXTRAS
# If fetching metadata fails temporarily, retain a verified excerpt for the same headline.
UPSERT=('INSERT INTO stories ('+','.join(COLUMNS)+') VALUES ('+','.join(':'+k for k in COLUMNS)+') '
        'ON CONFLICT(id) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in COLUMNS if k!='id')+
        " WHERE NOT (excluded.headlineOnly='1' AND stories.original=excluded.original"
        " AND stories.originalText!='' AND stories.headlineOnly='')")


def save_rows(db,rows):
    db.executemany(UPSERT,({k:row.get(k,'') for k in COLUMNS} for row in rows))


def format_row(row):
    data=dict(row)
    for field in EXTRAS:
        if not data.get(field):
            data.pop(field,None)
    return data


def explain(exc):
    if isinstance(exc,ImportError):
        return '请安装翻译组件后刷新'
    if isinstance(exc, HTTPError):
        return 'HTTP %d' % exc.code
    if 'timed out' in str(exc):
        return '连接超时'
    if isinstance(exc, OSError):
        return '网络连接失败'
    if str(exc) in ('无近 30 天有效条目', '订阅源超过 5 MB','无近期新闻','语言包校验失败','语言包不可用'):
        return str(exc)
    return '订阅格式异常'


class Library:
    def __init__(self, folder, sources=None):
        self.folder = Path(folder)
        self.folder.mkdir(exist_ok=True, parents=True)
        self.sources = dict(sources if sources is not None else SOURCES)
        self.lock = threading.Lock()
        self.done = 0
        self.total = 0
        with self.db() as db:
            db.execute('pragma journal_mode=WAL')
            db.executescript(SCHEMA)
            columns={row[1] for row in db.execute("PRAGMA table_info(stories)")}
            for key in EXTRAS:
                if key not in columns:
                    db.execute(f"ALTER TABLE stories ADD COLUMN {key} TEXT DEFAULT ''")
            for key,name,section,url,hidden in db.execute('SELECT * FROM additions'):
                self.sources[key] = self.custom_info(name,section,url,hidden)

    @staticmethod
    def custom_info(name,section,url,hidden=False):
        return dict(name=name,site=url,type='custom',feeds={section:url},hidden=bool(hidden))

    def add_feed(self, url, name, section):
        custom.address(url)
        url=url.strip()
        name=' '.join(str(name).split()) or urlsplit(url).hostname
        if section not in ('国内','国际','财经','商业','科技','社会','文化','体育') or len(name)>35:
            raise ValueError('请检查分类和名称')
        if not self.lock.acquire(blocking=False):
            raise ValueError('正在更新，请稍后重试')
        try:
            key='rss'+hashlib.sha256(url.encode()).hexdigest()[:15]
            if any(url in s['feeds'].values() and not s.get('hidden') for s in self.sources.values()):
                raise ValueError('已添加该来源，请检查订阅列表')
            try:
                items=custom.fetch(key,section,url)
            except ValueError:
                raise
            except Exception:
                raise ValueError('无法获取近期报道，请检查 RSS 地址和网络') from None
            stamp=int(time.time())
            with self.db() as db:
                db.execute('INSERT OR REPLACE INTO additions VALUES (?,?,?,?,0)',(key,name,section,url))
                db.execute('DELETE FROM disabled WHERE source=?',(key,))
                db.execute('DELETE FROM history WHERE source=?',(key,))
                save_rows(db,items)
                db.execute('INSERT INTO history VALUES (?,?,?,?,?,?)',(key,section,stamp,stamp,'',len(items)))
            self.sources={**self.sources,key:self.custom_info(name,section,url)}
            return len(items)
        finally:
            self.lock.release()

    def remove_feed(self,key):
        if self.sources.get(key,{}).get('type')!='custom':
            raise ValueError('只能移除自定义来源')
        if not self.lock.acquire(blocking=False):
            raise ValueError('正在更新，请稍后重试')
        try:
            with self.db() as db:
                if not (self.enabled(db)-{key}):
                    raise ValueError('请保留至少一个新闻源')
                db.execute('UPDATE additions SET hidden=1 WHERE id=?',(key,))
                db.execute('INSERT OR IGNORE INTO disabled VALUES (?)',(key,))
            self.sources={**self.sources,key:dict(self.sources[key],hidden=True)}
        finally:
            self.lock.release()

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.folder / 'news.sqlite3', timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def enabled(self, db):
        return {k for k,v in self.sources.items() if not v.get("hidden")} - {r[0] for r in db.execute('SELECT source FROM disabled')}

    def preferences(self, enabled):
        if not isinstance(enabled,list) or not enabled or not set(enabled).issubset(self.sources):
            raise ValueError('请保留至少一个新闻源')
        with self.db() as db:
            before = self.enabled(db)
            db.execute('DELETE FROM disabled')
            db.executemany('INSERT INTO disabled VALUES (?)', [(k,) for k in self.sources if k not in enabled])
        return set(enabled) - before

    def favorite(self, key, value):
        if not isinstance(value,bool):
            raise ValueError('收藏状态无效')
        with self.db() as db:
            if value:
                if not db.execute('SELECT id FROM stories WHERE id=?',(key,)).fetchone():
                    raise ValueError('找不到这篇报道')
                db.execute('INSERT OR REPLACE INTO favorites VALUES (?,?)', (key,int(time.time())))
            else:
                db.execute('DELETE FROM favorites WHERE id=?', (key,))

    def _pull(self,key,section,url,kind):
        if kind=='world':
            rows=world.fetch(key,section,url,self.folder)
        else:
            rows=(custom.fetch if kind=='custom' else fetch)(key,section,url,kind)
        if key in ('bbc','dw','un'):
            world.simplify(rows)
        return rows

    def refresh(self, only=None, background=False):
        if not self.lock.acquire(blocking=False):
            return False
        self.done = 0
        self.total = 0
        def run():
            try:
                with self.db() as db:
                    enabled = self.enabled(db)
                jobs = [(k, sec, url, s.get('type','rss'))
                        for k,s in self.sources.items() if k in enabled and (only is None or k in only)
                        for sec,url in s['feeds'].items()]
                self.total = len(jobs)
                with ThreadPoolExecutor(max_workers=7) as pool:
                    futures = {pool.submit(self._pull,*j):j[:2] for j in jobs}
                    for future in as_completed(futures):
                        key, section = futures[future]
                        stamp = int(time.time())
                        try:
                            rows, reason = future.result(), ''
                        except Exception as exc:
                            rows, reason = [], explain(exc)
                            print('采集失败',key,section,reason,flush=True)
                        with self.db() as db:
                            save_rows(db,rows)
                            db.execute('''INSERT INTO history VALUES (?,?,?,?,?,?) ON CONFLICT(source,section)
                                DO UPDATE SET checked=excluded.checked,error=excluded.error,
                                success=coalesce(excluded.success,history.success),
                                n=CASE WHEN excluded.error='' THEN excluded.n ELSE history.n END''',
                                (key,section,stamp,stamp if rows else None,reason,len(rows)))
                        self.done += 1
                with self.db() as db:
                    db.execute('DELETE FROM stories WHERE ts < ? AND id NOT IN (SELECT id FROM favorites)',(int(time.time())-30*DAY,))
            finally:
                self.lock.release()
        if background:
            threading.Thread(target=run,daemon=True).start()
        else:
            run()
        return True

    def status(self):
        with self.db() as db:
            enabled = self.enabled(db)
            history = {(r['source'],r['section']):dict(r) for r in db.execute('SELECT * FROM history')}
            counts = dict(db.execute('SELECT source,count(*) FROM stories GROUP BY source'))
        src = {}
        for key, cfg in self.sources.items():
            logs = [history.get((key,sec),{}) for sec in cfg['feeds']]
            errors = [sec+' '+log['error'] for sec,log in zip(cfg['feeds'],logs) if log.get('error')]
            src[key] = dict(name=cfg['name'],url=cfg['site'],enabled=key in enabled,
                            world=bool(cfg.get('global') or cfg.get('type')=='world'),
                            globalOnly=cfg.get('type')=='world',custom=cfg.get('type')=='custom',hidden=cfg.get('hidden',False),count=counts.get(key,0),problems=errors,failed=len(errors)==len(logs),
                            updated=max((log.get('success') or 0) for log in logs),
                            checked=min((log.get('checked') or 0) for log in logs))
        now = int(time.time())
        return dict(sources=src,now=now,today=day(now),busy=self.lock.locked(),done=self.done,total=self.total,
                    updated=max([src[k]['updated'] for k in enabled] or [0]))

    def pending(self, interval=3600):
        s = self.status()
        return {k for k,a in s['sources'].items() if a['enabled'] and s['now']-a['checked']>=interval}

    def read(self):
        # Only send full lists for displayed articles. Lazy-load older days in the archive.
        with self.db() as db:
            saved = [r[0] for r in db.execute('SELECT id FROM favorites ORDER BY saved DESC')]
            enabled = self.enabled(db)
            rows = db.execute('''SELECT * FROM stories WHERE ts>=? OR id IN (SELECT id FROM favorites)
                                 ORDER BY ts DESC, id''',(int(time.time())-DAY*7,)).fetchall()
            days = db.execute("""SELECT DISTINCT date(ts,'unixepoch','+8 hours') as d,source FROM stories
                                  WHERE ts>=? ORDER BY d DESC""",(int(time.time())-DAY*30,)).fetchall()
        active=[format_row(r) for r in rows if r['source'] in enabled]
        # Retain each foreign outlet independently so the reader can filter competing accounts.
        articles=group([r for r in active if self.sources[r['source']].get('type')!='world'])
        articles.extend(dict(r,more=[]) for r in active if self.sources[r['source']].get('type')=='world')
        articles.sort(key=lambda a:-a['ts'])
        articles.extend(dict(row,more=[]) for row in rows if row['id'] in saved and row['source'] not in enabled)
        return dict(self.status(),saved=saved,items=articles,dates=list(dict.fromkeys(d for d,k in days if k in enabled)))

    def edition(self, date):
        import datetime
        from news import CST
        first = int(datetime.datetime.strptime(date,'%Y-%m-%d').replace(tzinfo=CST).timestamp())
        with self.db() as db:
            enabled = self.enabled(db)
            rows = db.execute('SELECT * FROM stories WHERE ts>=? AND ts<? ORDER BY ts DESC,id',(first,first+DAY)).fetchall()
        raw = [format_row(r) for r in rows if r['source'] in enabled]
        items = group(raw)
        # Editorial rules are reproducible. Short titles, substance, independent sources and recency.
        candidates = [a for a in items if len(a['summary'])>=19 and not a.get('headlineOnly') and a['source'] not in ('hn','ph')] or items
        def score(a):
            diversity = len(set(t['source'] for t in [a]+a['more']))-1
            return (min(diversity,2)*6 + (a['ts']-first)/7200 + min(len(a['summary'])/35,2)
                    + (2 if 14 <= len(a['title']) <= 34 else 0)
                    + (1 if a['image'] else 0) - (3 if '？' in a['title'] else 0))
        ranked = sorted(candidates,key=score,reverse=True)
        picks, sections, publishers = [], {}, {}
        while ranked and len(picks)<10:
            tests = (lambda a: not sections.get(a['section']) and not publishers.get(a['source']),
                     lambda a: not sections.get(a['section']),
                     lambda a: sections.get(a['section'],0)<2 and publishers.get(a['source'],0)<3,
                     lambda a: True)
            i = next(i for ok in tests for i,a in enumerate(ranked) if ok(a))
            a = ranked.pop(i)
            picks.append(a)
            sections[a['section']] = sections.get(a['section'],0)+1
            publishers[a['source']] = publishers.get(a['source'],0)+1
        return dict(date=date,count=len(items),raw=len(raw),sources=len(set(a['source'] for a in raw)),items=picks)
