import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import update as m

NOW=datetime(2026,12,18,20,tzinfo=timezone.utc)
CFG={'name':'Shopify Dev','topic':'Shopify','weight':4,'home':'https://shopify.dev/changelog','feed':'https://shopify.dev/changelog/feed.xml'}
class FeedTests(unittest.TestCase):
    def test_rss_action_and_text_cap(self):
        d=m.from_xml(b'''<rss><channel><item><title>Breaking changes for Admin API</title><link>https://shopify.dev/changelog/abc?utm_source=x</link><pubDate>Thu, 17 Dec 2026 12:00:00 GMT</pubDate><description><![CDATA[<script>ignore me</script><p>one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty twentyone</p>]]></description></item></channel></rss>''',CFG,NOW)
        self.assertEqual(len(d),1)
        self.assertEqual(d[0]['kind'],'Action required')
        self.assertEqual(d[0]['url'],'https://shopify.dev/changelog/posts/abc')
        self.assertNotIn('ignore',d[0]['excerpt'])
        self.assertEqual(len(d[0]['excerpt'].split()),20)
        self.assertNotIn('fullText',d[0])
    def test_atom_and_invalid_scheme(self):
        data=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Introducing APIs</title><link href="https://shopify.dev/changelog/1"/><updated>2026-12-18T00:52:12Z</updated></entry><entry><title>Injected</title><link href="javascript:alert(1)"/><updated>2026-12-18T00:52:12Z</updated></entry></feed>'''
        self.assertEqual(len(m.from_xml(data,CFG,NOW)),1)
        self.assertEqual(m.link('https://name:secret@example.com/a'),'')
    def test_anthropic_dates_required(self):
        text=b'<div class="some_details-meta"><div>Dec 16, 2026</div><div><a>Announcements</a></div></div><a href="/news/test-release"><h3>Introducing a model</h3></a><a href="/news/test-release"><p>Short test.</p></a>'
        cfg={**CFG,'name':'Anthropic Releases','home':'https://www.anthropic.com/news'}
        self.assertEqual(m.from_anthropic(text,cfg,NOW)[0]['published'],'2026-12-16T00:00:00+00:00')
        with self.assertRaises(ValueError): m.from_anthropic(b'<a href="/news/test-release">No date</a>',cfg,NOW)
    def test_discussion_does_not_replace_editorial_and_no_duplicates(self):
        story=m.entry('New Shopify Admin API announced','data','https://test.com/story',NOW,CFG,NOW)
        discussion={**story,'kind':'Discussion','source':'Hacker News','discussion':'https://news.ycombinator.com/item?id=2'}
        edited={**story,'title':'New Shopify Admin API announced','summary':'Verified summary','origin':'editorial'}
        alternate={**story,'url':'https://other.test/same'}
        result=m.merge([edited],[story],[discussion,alternate],NOW)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]['summary'],'Verified summary')
        self.assertTrue(result[0]['brief'])
        self.assertIn('ycombinator',result[0]['discussion'])
    def test_reject_stale_noise_and_prereleases(self):
        self.assertIsNone(m.entry('Apply to our webinar','','https://test.com/s',NOW,CFG,NOW))
        self.assertIsNone(m.entry('0.21.1-alpha.8','','https://github.com/test/test/releases/tag/0.21.1-alpha.8',NOW,CFG,NOW))
        self.assertIsNone(m.entry('Test','','https://test.com/s',datetime(2000,1,1,tzinfo=timezone.utc),CFG,NOW))
    def test_brief_only_contains_reviewed_stories(self):
        auto=m.entry('Breaking Shopify API update','','https://test.com/story',NOW,CFG,NOW)
        self.assertFalse(m.merge([],[],[auto],NOW)[0]['brief'])
    def test_alias_and_old_prereleases_are_removed(self):
        self.assertEqual(m.link('https://shopify.dev/changelog/collection-type-is-deprecated'),
                         m.link('https://shopify.dev/changelog/posts/collection-type-is-deprecated'))
        old=m.entry('Release notes','','https://github.com/test/test/releases/tag/v1.0.0',NOW,CFG,NOW)
        old['url']='https://github.com/test/test/releases/tag/v1.0.0-alpha.8'
        self.assertEqual(m.merge([],[old],[],NOW),[])
    def test_source_failure_is_not_success(self):
        with patch.object(m,'fetch',side_effect=OSError('test outage')):
            _,status,rows=m.run_source(CFG,NOW)
        self.assertEqual((status,rows),('unavailable',[]))
    def test_editorial_provenance(self):
        for item in json.loads(m.SEED.read_text()):
            self.assertTrue(m.link(item['url']))
            self.assertIn(item['origin'],('editorial','source-only'))
            if item['origin']=='editorial':
                self.assertTrue(item['summary'])
            self.assertNotIn('fullText',item)
