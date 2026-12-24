import importlib.util
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('ingest_constitution',Path(__file__).resolve().parents[3]/'scripts/ingest_constitution.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ExtractionTests(unittest.TestCase):
    def test_inline_amendment_marker_does_not_change_legal_word(self):
        tree=m.Tree('<p>আইন<span class="footnote" title="সংশোধন"><sup>1</sup></span>[সংশোধিত]।</p>').root
        self.assertEqual(m.clean(tree.text()),'আইন[সংশোধিত]।')
        note=next(n for n in tree.walk() if n.has('footnote'))
        self.assertEqual(note.attrs['title'],'সংশোধন')
    def test_only_layout_whitespace_changes(self):
        text='বিস্\u200cমিল্লাহির\u00a0রহিম\n\n  বাংলা৷'
        self.assertEqual(m.clean(text),'বিস্\u200cমিল্লাহির রহিম\nবাংলা৷')
    def test_entities_and_nested_paragraphs(self):
        tree=m.Tree('<div><p>“বাংলা” &amp; English</p><p>[***]<br>পরের লাইন।</p></div>').root
        self.assertEqual(m.clean(tree.text()),'“বাংলা” & English\n[***]\nপরের লাইন।')
if __name__=='__main__':unittest.main()
