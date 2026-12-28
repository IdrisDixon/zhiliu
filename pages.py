"""Produce only public assets and configured news, never export the reader's local library."""
import collections
import datetime
import json
from pathlib import Path
import shutil
import tempfile
if __name__=='__main__':
    from runtime import select_python
    select_python()

from library import ROOT, Library
from news import CST, DAY, group


def write(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')),encoding='utf8')


def build(lib, out):
    snapshot = lib.read()
    if any(s['custom'] for s in snapshot['sources'].values()) or snapshot['saved']:
        raise ValueError('请使用专用的发布缓存')
    if not snapshot['items'] or not any(a['enabled'] and not a['failed'] for a in snapshot['sources'].values()):
        raise RuntimeError('没有获得有效更新，保留上次部署')
    out.mkdir(exist_ok=True)
    (out/'days').mkdir(exist_ok=True)
    for name in ('mark.svg','globe.svg','app.js','pages.js','world.js','places.js','style.css'):
        shutil.copyfile(ROOT/'assets'/name,out/name)
    main=(ROOT/'assets/index.html').read_text().replace('<script defer src="./app.js"', '<script defer src="./pages.js"></script>\n  <script defer src="./app.js"')
    (out/'index.html').write_text(main)
    with (out/'style.css').open('a') as css:
        css.write('\n.addFeed{display:none}\n')
    (out/'.nojekyll').touch()
    snapshot['available']={}
    with lib.db() as db:
        for date in snapshot['dates']:
            start=int(datetime.datetime.strptime(date,'%Y-%m-%d').replace(tzinfo=CST).timestamp())
            all_rows=[dict(r) for r in db.execute('SELECT * FROM stories WHERE ts>=? AND ts<? ORDER BY ts DESC,id',(start,start+DAY)) if r['source'] in lib.sources]
            totals=collections.Counter(x['source'] for x in all_rows)
            edition=lib.edition(date)
            edition['totals']=totals
            snapshot['available'][date]=list(totals)
            # Additional candidates let visitors filter a daily issue by their own subscriptions.
            extra=[]
            for source in totals:
                extra.extend(group([x for x in all_rows if x['source']==source])[:10])
            edition['extra']=group(sorted(extra,key=lambda a:-a['ts']))
            write(out/'days'/f'{date}.json',edition)
    write(out/'news.json',snapshot)
    print(f"静态站点已生成，{len(snapshot['items'])} 条新闻，{len(snapshot['dates'])} 期简报")


def main():
    lib=Library(ROOT/'.pages-cache')
    lib.refresh()
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        ready=Path(tmp)/'site'
        build(lib,ready)
        target=ROOT/'dist'
        if target.exists():
            if not (target/'news.json').is_file() or not (target/'.nojekyll').exists():
                raise RuntimeError('dist 已存在且不属于知流，请先移开该目录')
            target.rename(Path(tmp)/'previous')
        ready.rename(target)


if __name__=='__main__':
    main()
