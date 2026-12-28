#!/usr/bin/env python3
import argparse
import json
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if __name__=='__main__':
    from runtime import select_python
    select_python()

from library import ROOT, Library
from news import day

STATIC = {
    '/': ('index.html','text/html'), '/style.css': ('style.css','text/css'),
    '/world.js': ('world.js','text/javascript'), '/places.js': ('places.js','text/javascript'),
    '/app.js': ('app.js','text/javascript'), '/mark.svg': ('mark.svg','image/svg+xml'),
    '/globe.svg': ('globe.svg','image/svg+xml')
}


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, kind='application/json', code=200):
        if not isinstance(data,bytes):
            data = json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' https: data:; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def check(self):
        host = self.headers.get('Host','')
        if host not in ('127.0.0.1:%d'%self.server.server_port,'localhost:%d'%self.server.server_port):
            return False
        if self.command=='GET' and self.path.split('?',1)[0]=='/' and self.headers.get('Sec-Fetch-Mode')=='navigate':
            return True
        origin = self.headers.get('Origin')
        return (not origin or origin=='http://'+host) and self.headers.get('Sec-Fetch-Site','none') in ('none','same-origin')

    def do_GET(self):
        if not self.check():
            return self.reply({'error':'仅允许本机访问'},code=403)
        target = urllib.parse.urlsplit(self.path)
        path = target.path
        lib = self.server.lib
        if path in STATIC:
            file,kind = STATIC[path]
            return self.reply((ROOT/'assets'/file).read_bytes(),kind)
        if path=='/api/news':
            return self.reply(lib.read())
        if path=='/api/status':
            return self.reply(lib.status())
        if path=='/api/brief':
            try:
                date = urllib.parse.parse_qs(target.query).get('date',[day(time.time())])[0]
                return self.reply(lib.edition(date))
            except (ValueError,OverflowError):
                return self.reply({'error':'日期无效'},code=400)
        return self.reply({'error':'找不到页面'},code=404)

    def do_POST(self):
        if not self.check() or self.headers.get_content_type()!='application/json' or self.headers.get('X-Zhiliu')!='1':
            return self.reply({'error':'请求来源无效'},code=403)
        lib = self.server.lib
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 1<=size<=8192:
                raise ValueError('请求长度无效')
            body = json.loads(self.rfile.read(size))
            if self.path=='/api/favorite':
                lib.favorite(str(body['id']), body['value'])
            elif self.path=='/api/add':
                n=lib.add_feed(body['url'],body.get('name',''),body['section'])
                return self.reply({'count':n})
            elif self.path=='/api/remove':
                lib.remove_feed(str(body['id']))
            elif self.path=='/api/sources':
                if lib.lock.locked():
                    raise ValueError('正在更新，请稍后保存')
                new = lib.preferences(body['enabled'])
                if new:
                    lib.refresh(new,background=True)
            elif self.path=='/api/refresh':
                lib.refresh(background=True)
            else:
                return self.reply({'error':'找不到页面'},code=404)
            return self.reply(lib.status())
        except (ValueError, TypeError, KeyError) as exc:
            return self.reply({'error':str(exc)[:100]},code=400)

    def log_message(self, *args):
        pass


def run():
    ap = argparse.ArgumentParser(description='知流，个人新闻聚合')
    ap.add_argument('--data',default=str(ROOT/'data'))
    ap.add_argument('--port',type=int,default=8926)
    ap.add_argument('--no-browser',action='store_true')
    ap.add_argument('--refresh',action='store_true',help='更新一次并退出')
    ap.add_argument('--export',nargs='?',const=day(time.time()),help='将当天或指定日的简报导出成 Markdown')
    ap.add_argument('--interval',type=int,default=60,help='间隔分钟，0 表示只手动更新')
    opts = ap.parse_args()
    lib = Library(opts.data)
    if opts.refresh:
        lib.refresh()
        src = lib.status()['sources']
        for s in src.values():
            if s['enabled']:
                print(s['name'],s['count'],' '.join(s['problems']))
        if all(s['failed'] for s in src.values() if s['enabled']):
            return 1
    if opts.export:
        brief = lib.edition(opts.export)
        if not brief['items']:
            print('当天还没有收录新闻', file=sys.stderr)
            return 1
        text = ['# '+brief['date']+' 每日简报']
        for i in brief['items']:
            text.append('## '+i['title'])
            if i['summary']:
                text.append(i['summary'])
            for a in [i]+i['more']:
                text.append('['+lib.sources[a['source']]['name']+']('+a['url']+')')
        filename = lib.folder / (brief['date']+'.md')
        filename.write_text('\n\n'.join(text)+'\n')
        print(filename)
    if opts.refresh or opts.export:
        return 0
    try:
        server = ThreadingHTTPServer(('127.0.0.1',opts.port),Handler)
    except OSError:
        if opts.port!=8926:
            raise
        import urllib.request
        try:
            with urllib.request.urlopen('http://127.0.0.1:8926/api/status',timeout=.8) as res:
                status = json.load(res)
            if 'sources' in status and 'today' in status and not opts.no_browser:
                webbrowser.open('http://127.0.0.1:8926/')
                return 0
        except Exception:
            pass
        server = ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server.lib = lib
    url = 'http://127.0.0.1:%d/' % server.server_port
    print('知流  '+url+'   按 Control + C 停止',flush=True)
    def schedule():
        due = lib.pending(max(10,opts.interval)*60)
        if due:
            lib.refresh(due,background=True)
    if opts.interval>0:
        schedule()
        def periodic():
            while True:
                time.sleep(60)
                schedule()
        threading.Thread(target=periodic,daemon=True).start()
    if not opts.no_browser:
        threading.Timer(.4,webbrowser.open,args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__=='__main__':
    sys.exit(run())
