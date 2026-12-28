import io
import json
from pathlib import Path
import zipfile
import hashlib
import tempfile
import time
import unittest
from unittest.mock import patch

from library import Library, SOURCES, save_rows
import translate
import world


NOW=1798441200


def rss(url='https://www.pbs.org/news/test',creator='Associated Press',body='First sentence. A short second sentence. Third sentence.'):
    return f'''<rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><item>
    <title>Example headline</title><link>{url}</link><dc:creator>{creator}</dc:creator>
    <pubDate>Mon, 28 Dec 2026 06:00:00 GMT</pubDate>
    <description><![CDATA[<script>x()</script><p>{body}</p>]]></description>
    </item></channel></rss>'''.encode()


class Publishers(unittest.TestCase):
    def test_wire_credits(self):
        rows=world.collect('ap','国际',rss(),NOW)
        self.assertEqual(rows[0]['via'],'PBS 刊载')
        self.assertEqual(rows[0]['summary'],'First sentence. A short second sentence.')
        self.assertFalse(world.collect('ap','国际',rss(creator='PBS Staff'),NOW))
        self.assertFalse(world.collect('ap','国际',rss('https://other.example/'),NOW))

    def test_reuters_requires_positive_attribution(self):
        url='https://www.channelnewsasia.com/world/test'
        html=b'<head><meta name="description" content="A sample news story."></head>'
        with patch('world.request',return_value=html):
            self.assertEqual(world.metadata(url,'reuters'),('',''))
        with patch('world.request',return_value=html+b'<p>Source: Reuters</p>'):
            self.assertEqual(world.metadata(url,'reuters')[0],'A sample news story.')
        with patch('world.time.time',return_value=NOW),patch('world.request',return_value=rss(url)),patch('world.metadata',return_value=('','')):
            with self.assertRaisesRegex(ValueError,'无近期新闻'):
                world.acquire('reuters','国际','https://example.org')

    def test_native_json(self):
        content=dict(title='日本测试标题',description='日本一处公园今日重新开放。',page_url='/nhkworld/zh/news/test/',public_at=NOW*1000)
        rows=world.collect('nhk','国际',json.dumps({'data':[content,dict(content,page_url='https://other.example/')]}),NOW)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['url'],'https://www3.nhk.or.jp/nhkworld/zh/news/test/')
        self.assertEqual(rows[0]['summary'],content['description'])
        self.assertEqual(rows[0]['ts'],NOW)

    def test_deny_xml_entities_and_invalid_urls(self):
        with self.assertRaises(ValueError):
            world.collect('npr','国际',b'<!DOCTYPE xml><rss/>',NOW)
        self.assertFalse(world.collect('npr','国际',rss('javascript:alert(1)'),NOW))

    def test_atom_sitemap(self):
        xml='''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A product</title>
        <updated>2026-12-28T14:42:07+08:00</updated><link rel="alternate" href="https://example.org/123"/>
        <content type="html">&lt;p&gt;Simple calendar&lt;/p&gt;&lt;p&gt;Discussion&lt;/p&gt;</content></entry></feed>'''
        self.assertEqual(world.collect('ph','科技',xml.encode(),NOW)[0]['summary'],'Simple calendar')
        xml='''<urlset xmlns:news="urn:news"><url><loc>https://www.cnn.com/example</loc>
        <news:news><news:title>Some real news</news:title><news:publication_date>2026-12-28T00:00:00Z</news:publication_date>
        </news:news></url></urlset>'''
        self.assertEqual(world.collect('cnn','国际',xml.encode(),NOW)[0]['title'],'Some real news')

    def test_missing_lead_and_metadata(self):
        r=world.collect('hn','科技',rss('https://example.com/story#anchor',body='Article URL: https://example.com/story'),NOW)[0]
        self.assertFalse(r['summary'])
        self.assertTrue(r['url'].endswith('#anchor'))
        with patch('custom.download',side_effect=OSError('offline')):
            world.description(r)
        self.assertFalse(r['summary'])
        with patch('custom.download',return_value=b'<meta property="og:description" content="A helpful article introduction from its author.">'):
            world.description(r)
        self.assertEqual(r['summary'],'A helpful article introduction from its author.')


class Translation(unittest.TestCase):
    def test_download_checks_each_mirror_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'model-fixture'
            package=io.BytesIO()
            with zipfile.ZipFile(package,'w') as z:
                for name in ['sentencepiece.model','model/config.json','model/model.bin','model/shared_vocabulary.json','README.md','metadata.json']:
                    z.writestr(root.name+'/'+name,'tested')
            digest=hashlib.sha256(package.getvalue()).hexdigest()
            package.seek(0)
            with patch.object(translate,'MODEL',root),patch.object(translate,'SHA',digest),patch(
                'translate.urllib.request.urlopen',side_effect=[OSError(),io.BytesIO(b'bad hash'),package]) as request:
                translate.prepare()
                translate.prepare()
                self.assertEqual(request.call_count,3)
            self.assertEqual((root/'model/model.bin').read_text(),'tested')

    def test_financial_and_legal_senses(self):
        legal,names=translate.prepare_sentence('France charges a company over export violations')
        self.assertIn('accuses',legal)
        price,_=translate.prepare_sentence('The service charges a fee over $30')
        self.assertNotIn('accuses',price)
        self.assertGreater(translate.translation_score('21 passengers','21名乘客'),
                           translate.translation_score('21 passengers','乘客，'))

    def test_cache_and_originals(self):
        rows=[dict(source='bbcworld',title='Sample headline',summary='Sample description.'),
              dict(source='hn',title='Sample headline',summary='')]
        with tempfile.TemporaryDirectory() as folder:
            with patch('translate.generate',return_value=['示例标题','这是摘要。']) as model:
                for _ in range(2):
                    run=[x.copy() for x in rows]
                    translate.translate_stories(run,folder)
            model.assert_called_once_with(['Sample headline','Sample description.'])
        self.assertEqual(run[0]['title'],'示例标题')
        self.assertEqual(run[0]['summary'],'这是摘要。')
        self.assertEqual(run[0]['originalText'],rows[0]['summary'])
        self.assertEqual(run[1]['summary'],'示例标题')
        self.assertTrue(run[1]['headlineOnly'])
        self.assertEqual(translate.normalize('▁试 验,  完成.'),'试验，完成。')

    def test_missing_metadata_keeps_prior_translation(self):
        with tempfile.TemporaryDirectory() as folder:
            lib=Library(folder,{'ap':SOURCES['ap']})
            row=world.collect('ap','国际',rss(),NOW)[0]
            row.update(ts=int(time.time()),original='Original title',title='测试标题',
                       originalText='Complete text.',summary='完整摘要。')
            with lib.db() as db:
                save_rows(db,[row])
                save_rows(db,[dict(row,headlineOnly='1',summary='测试标题',originalText='')])
            self.assertEqual(lib.read()['items'][0]['summary'],'完整摘要。')

    def test_world_sources_remain_filterable(self):
        with tempfile.TemporaryDirectory() as folder:
            lib=Library(folder,{k:SOURCES[k] for k in ('ap','bbcworld')})
            def fetch(key,section,url,folder):
                a=world.collect('ap',section,rss(),NOW)[0]
                return [dict(a,id=key,source=key,url=url,title='完全相同的标题',original='Example headline',
                             originalText='The lead.',summary='这是一条中文摘要。',ts=int(time.time()))]
            with patch('world.fetch',side_effect=fetch):
                lib.refresh()
            result=lib.read()
            self.assertEqual(len(result['items']),2)
            self.assertTrue(all(s['world'] for s in result['sources'].values()))
            self.assertEqual(result['items'][0]['originalText'],'The lead.')
            lib.preferences(['ap'])
            self.assertEqual([r['source'] for r in lib.read()['items']],['ap'])


if __name__=='__main__':
    unittest.main()
