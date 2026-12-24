#!/usr/bin/env python3
"""Offline government HTML -> quarantine candidates. Never releases or trains."""
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'staging/constitution'
URL = 'https://bdlaws.minlaw.gov.bd/act-print-957.html'
BN = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
class Node:
    def __init__(self, tag='', attrs=()):
        self.tag, self.attrs, self.children = tag, dict(attrs), []
    def has(self, cls): return cls in self.attrs.get('class', '').split()
    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node): yield from child.walk()
    def text(self, notes=False):
        if self.tag in ('script', 'style') or (not notes and self.has('footnote')): return ''
        s = ''.join(c.text(notes) if isinstance(c, Node) else c for c in self.children)
        return '\n'+s+'\n' if self.tag in ('p','div','br','section','li','tr') else s
class Tree(HTMLParser):
    VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Node(); self.stack = [self.root]; self.feed(html)
    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs); self.stack[-1].children.append(n)
        if tag not in self.VOID: self.stack.append(n)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID: self.handle_endtag(tag)
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,0,-1):
            if self.stack[i].tag == tag:
                del self.stack[i:]; break
    def handle_data(self, data): self.stack[-1].children.append(data)
def clean(s):
    return '\n'.join(y for y in (re.sub(r'[\t\r\f\v \u00a0]+',' ',x).strip() for x in s.split('\n')) if y)
def sha(b): return hashlib.sha256(b).hexdigest()
def dump(name, obj): (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def jsonl(path, rows): path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
def main():
    raw=(OUT/'source/act-print-957.html').read_bytes()
    nodes=list(Tree(raw.decode('utf-8')).root.walk())
    common=dict(source_id='SRC-004',source_url=URL,source_sha256=sha(raw),language='bn',
        split_group='SRC-004',split=None,excluded_from_training=True,license='needs_review',
        verification_status='factual_verification_pending',editorial_status='pending_coordinator_review',
        reviewer_type='automated',version_scope='Government website snapshot; current operative law not certified')
    pre=next(n for n in nodes if n.has('act-role-style'))
    preamble=clean(next(n for n in nodes if n.tag=='section' and any(c is pre for c in n.walk())).text())
    assert 'প্রস্তাবনা' in preamble and 'আমরা, বাংলাদেশের জনগণ' in preamble
    rows=[n for n in nodes if n.has('lineremoves')]
    assert len(rows)==170, len(rows)
    docs=[dict(common,id='CONST-BN-PREAMBLE',kind='preamble',text=preamble,evidence_locator='preamble')]
    parts=[]
    for i,row in enumerate(rows,1):
        title=clean(next(n for n in row.walk() if n.has('txt-head')).text())
        text=clean(next(n for n in row.walk() if n.has('txt-details')).text())
        headings=[clean(n.text()) for n in row.walk() if n.has('act-part-group') or n.has('act-chapter-group')]
        m=re.match(r'^\[?\s*([০-৯]+[ক-হ]?)\s*[।৷.]',text)
        number=m.group(1) if m else None
        assert text and '\ufffd' not in text
        docs.append(dict(common,id=f'CONST-BN-ROW-{i:03}',kind='article',article_number=number,
            title=title,headings=headings,text=text,evidence_locator=f'article row {i}',content_hash=sha(text.encode())))
        parts.extend(headings+[title,text])
    numbers={r['article_number'].translate(BN) for r in docs if r.get('article_number')}
    missing=[str(i) for i in range(1,154) if str(i) not in numbers]
    assert not missing, missing
    notes=[dict(marker=clean(n.text(True)),text=n.attrs['title']) for n in nodes if n.has('footnote') and n.attrs.get('title')]
    assert len(notes)>=100
    plain='গণপ্রজাতন্ত্রী বাংলাদেশের সংবিধান\n\n'+preamble+'\n\n'+'\n\n'.join(parts)
    plain+='\n\nসংশোধনীর টীকা (সরকারি HTML-এর টুলটিপ; মূল অনুচ্ছেদ থেকে পৃথক)\n\n'
    plain+='\n\n'.join('['+n['marker']+'] '+n['text'] for n in notes)+'\n'
    (ROOT/'snapshots/constitution-bn.txt').write_text(plain)
    jsonl(OUT/'documents.jsonl',docs); dump('amendment_notes.json',notes)
    queries={
        '১':['বাংলাদেশ কেমন রাষ্ট্র?','বাংলাদেশ কি স্বাধীন একটা দেশ? সংবিধানে কী লেখা?'],
        '৩':['বাংলাদেশের রাষ্ট্রভাষা কী?','আমাগো দেশের রাষ্টভাষা কি বাংলা?'],
        '৭':['সংবিধান অনুযায়ী সকল ক্ষমতার মালিক কে?'],
        '১৭':['সংবিধানে শিক্ষা সম্পর্কে কী বলা আছে?','পড়ালেখা নিয়ে সরকার কী করবে, সংবিধানে আছে?'],
        '২৭':['আইনের দৃষ্টিতে সকল নাগরিক কি সমান?','আইন কি সবার জন্য সমান নাকি আলাদা?'],
        '২৮':['সংবিধানে বৈষম্য সম্পর্কে কী বলা হয়েছে?'],
        '৩১':['আইনের আশ্রয় লাভের অধিকার সম্পর্কে সংবিধান কী বলে?'],
        '৩২':['জীবন ও ব্যক্তিস্বাধীনতার অধিকার সম্পর্কে কী লেখা আছে?'],
        '৩৯':['সংবিধানে বাক্-স্বাধীনতা সম্পর্কে কী আছে?','আমি যা ইচ্ছা তাই বলতে পারি? সংবিধানের লেখাটা দেখান।'],
        '৪১':['ধর্মীয় স্বাধীনতা সম্পর্কে সংবিধানে কী বলা হয়েছে?'],
        '৪৪':['মৌলিক অধিকার বলবৎ করার বিষয়ে কোন বিধান আছে?'],
        '১৫৩':['সংবিধান কবে কার্যকর হয় এবং কোন ভাষার পাঠ প্রাধান্য পায়?']}
    qa=[]
    for num,questions in queries.items():
        r=next(r for r in docs if r.get('article_number')==num)
        for q in questions:
            answer=f'সংরক্ষিত সরকারি পাঠের {num} অনুচ্ছেদে লেখা আছে:\n'+r['text']
            qa.append(dict(common,id=f'CONST-QA-{len(qa)+1:03}',document_id=r['id'],question=q,
                answer=answer,evidence_text=r['text'],evidence_locator=r['evidence_locator'],
                generation_method='automated_editorial_query_verbatim_answer',messages=[
                dict(role='system',content='সংরক্ষিত সরকারি সংবিধানের পাঠ অনুসারে উত্তর দিন। উদ্ধৃতি ও ব্যাখ্যা আলাদা রাখুন। বর্তমান কার্যকর আইন বা ব্যক্তিগত মামলার সিদ্ধান্ত দাবি করবেন না।'),
                dict(role='user',content=(q+'\n\nসরবরাহকৃত পাঠ:\n'+r['text']) if len(qa)%2==0 else q),dict(role='assistant',content=answer)]))
    jsonl(OUT/'sft_candidates.jsonl',qa)
    chunks=[]
    for r in docs:
        blocks=[]; buf=''
        for para in r['text'].splitlines():
            if buf and len(buf)+len(para)>1600: blocks.append(buf); buf=''
            buf+=('\n' if buf else '')+para
        if buf: blocks.append(buf)
        for i,text in enumerate(blocks,1):
            chunks.append(dict(common,id=f"{r['id']}-CHUNK-{i}",document_id=r['id'],
                title=r.get('title','প্রস্তাবনা'),article_number=r.get('article_number'),text=text,evidence_locator=r['evidence_locator']))
    jsonl(OUT/'retrieval_candidates.jsonl',chunks)
    inherited=[]; heldout=[]
    for rel in ('corpus/validated.jsonl','corpus/merged.jsonl','evaluation/heldout.jsonl'):
        for line in (ROOT/rel).read_text().splitlines():
            r=json.loads(line)
            if r.get('source_id')=='SRC-004' or r.get('split_group')=='SRC-004':
                inherited.append(dict(file=rel,id=r.get('id'),split=r.get('split'),split_group=r.get('split_group')))
                if rel.startswith('evaluation/') or r.get('split')=='test': heldout.append(r.get('id'))
    report=dict(article_rows=len(rows),preamble_records=1,amendment_notes=len(notes),
        base_articles_1_through_153_present=True,replacement_characters=plain.count('\ufffd'),
        sft_candidates=len(qa),retrieval_chunks=len(chunks),inherited_assignments=inherited,heldout_source_matches=heldout,
        split_policy='Unassigned; preserve SRC-004 as one group; never random-split articles',
        training_eligible=0,semantic_verification='pending',license='needs_review',
        completeness='Main HTML complete by row/number checks. Schedules OCR separate and unverified; not a verified full-text edition.')
    dump('validation.json',report)
    jsonl(ROOT/'quarantine/constitution_bn_pending.jsonl',[dict(common,id='SRC-004-CONSTITUTION-BN-HTML',
        snapshot_path='staging/constitution/source/act-print-957.html',text_path='snapshots/constitution-bn.txt',
        text=None,text_status='clean_main_body; schedules_ocr_unverified')])
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__': main()
