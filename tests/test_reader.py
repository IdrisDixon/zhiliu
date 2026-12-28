import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import custom
import news
import pages
from library import Library

EXAMPLE='https://example.org/feed'
CONFIG={'one':{'name':'媒体甲','site':EXAMPLE,'feeds':{'国内':EXAMPLE}},
        'two':{'name':'媒体乙','site':EXAMPLE,'feeds':{'科技':EXAMPLE+'2'}}}
NOW=1798441200

def example(source='one',title='全国铁路调整列车运行图，新增15条线路',now=NOW):
    return news.record(source,'国内',title,EXAMPLE+'/'+source,news.dt.datetime.fromtimestamp(now,news.CST).isoformat(),
        '<p>本段内容用于测试订阅源解析，数字和来源均为测试样本。</p><script>bad()</script>',[],now)


class Parser(unittest.TestCase):
    def test_rss(self):
        xml='''<rss><channel><item><title>测试样本标题</title><link>https://example.com/?a=1&amp;utm_source=x</link>
        <pubDate>Mon, 28 Dec 2026 06:00:00 GMT</pubDate><description><![CDATA[<script>alert(0)</script><p>这个段落的文本用来验证纯文本摘要提取。</p><img src="https://example.com/a.jpg">]]></description>
        </item></channel></rss>'''
        r=news.parse(xml.encode(),'one','国内',now=NOW)[0]
        self.assertEqual(r['summary'],'这个段落的文本用来验证纯文本摘要提取。')
        self.assertEqual(r['url'],'https://example.com/?a=1')
        self.assertEqual(r['image'],'https://example.com/a.jpg')

    def test_atom(self):
        xml='''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>测试样本一</title>
        <updated>2026-12-28T14:42:07+08:00</updated><link href="https://example.org/123"/></entry></feed>'''
        r=news.parse(xml.encode(),'one','国内',now=NOW)[0]
        self.assertEqual(r['url'],'https://example.org/123')
        self.assertEqual(r['summary'],'')

    def test_jsonp(self):
        a=dict(title='一篇测试新闻',url=EXAMPLE,focus_date='2026-12-28 13:32:00')
        raw=('test('+json.dumps({'data':{'list':[a]}})+');').encode()
        self.assertEqual(len(news.parse(raw,'one','国内','cctv',NOW)),1)

    def test_grouping(self):
        a=example()
        b=example('two','全国铁路调整列车运行图 新增15条线路！')
        c=example('three','全国铁路调整列车运行图 新增16条线路')
        d=example('four','全国铁路调整列车运行图，新增15条线路详情')
        result=news.group([a,b,c,d])
        self.assertEqual(len(result),2)
        self.assertEqual(len(result[0]['more']),2)

    def test_validation(self):
        self.assertEqual(news.clean_url('javascript:void(0)'),'')
        self.assertEqual(news.clean_url('file:///etc/hosts'),'')
        self.assertEqual(news.date_value('bad date'),0)
        self.assertEqual(news.day(news.date_value('2026-12-28T16:07:01Z')),'2026-12-29')
        for value in ['https://localhost/rss','http://example.org','https://unknown:80/path','https://name:pass@example.org/']:
            with self.assertRaises(ValueError):custom.address(value)
        for host in ['127.0.0.1','192.168.0.5','::1','169.254.169.254']:
            with self.assertRaises(ValueError):custom.public_ip(host)
        with self.assertRaises(ValueError):news.parse(b'<!DOCTYPE rss><rss/>','one','国内')
        self.assertIsNone(news.record('one','国内','错误的报道时间',EXAMPLE,'2018-07-01','',[],NOW))


class Cache(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=Library(self.tmp.name,CONFIG)
        self.now=int(time.time())

    def populate(self):
        def fake(src,*_):
            return [example(src,now=self.now)]
        with patch('library.fetch',side_effect=fake):
            self.db.refresh()
            self.db.refresh()

    def test_idempotent(self):
        self.populate()
        st=self.db.read()
        self.assertEqual(len(st['items']),1)
        self.assertEqual(len(st['items'][0]['more']),1)
        self.assertEqual(self.db.edition(news.day(self.now))['raw'],2)
        self.assertEqual(self.db.pending(),set())

    def test_failed_feed_keeps_cache(self):
        self.populate()
        with patch('library.fetch',side_effect=OSError('offline')):
            self.db.refresh({'one'})
        state=self.db.read()
        self.assertTrue(state['sources']['one']['failed'])
        self.assertFalse(state['sources']['two']['failed'])
        self.assertTrue(state['sources']['one']['updated'])
        self.assertEqual(len(state['items'][0]['more']),1)

    def test_static_separation(self):
        self.populate()
        target=Path(self.tmp.name)/'static'
        pages.build(self.db,target)
        self.assertFalse((target/'news.sqlite3').exists())
        self.assertIn('./app.js',(target/'index.html').read_text())
        item=self.db.read()['items'][0]
        self.db.favorite(item['id'],True)
        with self.assertRaises(ValueError):
            pages.build(self.db,target)

    def test_settings(self):
        self.populate()
        item=self.db.read()['items'][0]
        self.db.favorite(item['id'],True)
        other='two' if item['source']=='one' else 'one'
        self.db.preferences([other])
        new=Library(self.tmp.name,CONFIG)
        state=new.read()
        self.assertFalse(state['sources'][item['source']]['enabled'])
        self.assertIn(item['id'],state['saved'])
        self.assertEqual(new.edition(news.day(self.now))['raw'],1)
        new.favorite(item['id'],False)
        self.assertFalse(new.read()['saved'])
        with self.assertRaises(ValueError):new.preferences([])

    def test_custom(self):
        with patch('custom.fetch',side_effect=lambda src,*args:[example(src,now=self.now)]):
            n=self.db.add_feed('https://example.org/extra','新增媒体','国内')
        self.assertEqual(n,1)
        new=Library(self.tmp.name,CONFIG)
        k=next(key for key in new.sources if key.startswith('rss'))
        self.assertTrue(new.status()['sources'][k]['enabled'])
        new.remove_feed(k)
        self.assertTrue(Library(self.tmp.name,CONFIG).status()['sources'][k]['hidden'])

if __name__=='__main__':
    unittest.main()
