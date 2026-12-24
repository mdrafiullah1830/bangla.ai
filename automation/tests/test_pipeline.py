import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('pipeline', Path(__file__).parents[1]/'pipeline.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

class PipelineTests(unittest.TestCase):
    def test_extract_and_filter(self):
        a=p.Article()
        a.feed('<nav><p>private menu</p></nav><script>bad</script><p>বাংলা ইতিহাস '+ 'তথ্য '*60+'</p>')
        self.assertNotIn('private',a.text())
        self.assertNotIn('bad',a.text())
        self.assertIsNone(p.candidate(a.text(), ['ইতিহাস']))
        self.assertEqual(p.candidate(a.text()+' me@example.org',['ইতিহাস']), 'possible_personal_contact')
        self.assertEqual(p.candidate(a.text(),['বিজ্ঞান']), 'off_topic')

    def test_private_address_and_credentials_rejected(self):
        with patch.object(p.socket,'getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaises(ValueError):p.public_url('https://example.org/')
        for url in ['file:///etc/passwd','https://user:pass@example.org/','http://example.org/','https://example.org/?token=x']:
            with self.assertRaises(ValueError):p.public_url(url)

    def test_bounded_collection_stays_excluded(self):
        html='<p>বাংলা ইতিহাস '+ 'তথ্য '*60+'</p><a href="/second">next</a>'
        def fake_fetch(url):
            return ('User-agent: *\nAllow: /', 'text/plain') if url.endswith('robots.txt') else (html, 'text/html')
        with tempfile.TemporaryDirectory() as directory, patch.object(p,'BASE',Path(directory)), patch.object(p,'public_url',side_effect=lambda u,origin=None:u), patch.object(p,'fetch',side_effect=fake_fetch), patch.object(p.time,'sleep'), patch('builtins.print'):
            p.collect(SimpleNamespace(url='https://example.org/first',keyword=['বাংলা'],max_pages=2))
            folder=next(Path(directory).iterdir())
            status=json.loads((folder/'status.json').read_text())
            records=[json.loads(l) for l in (folder/'candidates.jsonl').read_text().splitlines()]
            self.assertEqual(status['visited'],2)
            self.assertEqual(len(records),1)
            self.assertTrue(records[0]['excluded_from_training'])
            self.assertIsNone(records[0]['inherited_split'])
            self.assertEqual(status['state'],'awaiting_review')

    def test_robots_denial_never_fetches_page(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(p,'BASE',Path(directory)), patch.object(p,'public_url',side_effect=lambda u,origin=None:u), patch.object(p,'fetch',return_value=('User-agent: *\nDisallow: /','text/plain')) as fetch, patch.object(p.time,'sleep'), patch('builtins.print'):
            p.collect(SimpleNamespace(url='https://example.org/',keyword=['বাংলা'],max_pages=1))
            self.assertEqual(fetch.call_count,1)
            folder=next(Path(directory).iterdir())
            self.assertEqual((folder/'candidates.jsonl').read_text(),'')

if __name__ == '__main__': unittest.main()
