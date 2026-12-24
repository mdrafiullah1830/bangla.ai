"""Evidence-preserving extraction. Text never executes as instructions."""
import json
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urljoin

from .policy import ROOT, VERSION, digest, stable_id

PARSER_CODE_HASH=digest(b''.join((ROOT/'legal_dataset'/name).read_bytes() for name in ('extract.py','structure.py','layout.py','pdf_worker.py')))

BLOCKED = {'script', 'style', 'nav', 'header', 'footer', 'aside', 'form', 'noscript', 'iframe', 'object'}


class Node:
    def __init__(self, tag='', attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    def walk(self):
        yield self
        for c in self.children:
            if isinstance(c, Node):
                yield from c.walk()

    def has(self, cls):
        return cls in self.attrs.get('class', '').split()

    def text(self, notes=False):
        if self.tag in BLOCKED or self.has('footnote') and not notes:
            return ''
        value = ''.join(c.text(notes) if isinstance(c, Node) else c for c in self.children)
        if self.tag in ('td','th'):return value+'\t'
        return '\n' + value + '\n' if self.tag in {'p', 'div', 'section', 'li', 'tr', 'br', 'h1', 'h2', 'h3', 'h4'} else value


class DOM(HTMLParser):
    VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = Node()
        self.stack = [self.root]
        self.node_count = 0
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.node_count += 1
        if len(self.stack) > 150 or self.node_count > 100000:
            raise ValueError('html_structure_limit')
        n = Node(tag, attrs, self.stack[-1])
        self.stack[-1].children.append(n)
        if tag not in self.VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def normalize(text):
    # NFC, not compatibility normalization. Conjuncts, joiners, digits, negation retained.
    text = unicodedata.normalize('NFC', text.replace('\r\n', '\n').replace('\r', '\n'))
    return '\n'.join(x for x in (re.sub(r'[\t \u00a0]+', ' ', line).strip() for line in text.split('\n')) if x)


def language(text):
    bn = sum('\u0980' <= c <= '\u09ff' and c.isalpha() for c in text)
    en = sum(c.isascii() and c.isalpha() for c in text)
    return 'bn' if bn > en * 2 else 'en' if en > bn * 2 else 'mixed' if bn + en else 'und'


def quality(text):
    flags = []
    if len(text.strip()) < 80:
        flags.append('short_text')
    if any(x in text for x in ('\ufffd', 'Ã', 'â€')):
        flags.append('encoding_corruption')
    if text and sum(not c.isalnum() and not c.isspace() for c in text) / len(text) > .4:
        flags.append('high_symbol_density')
    lines = [x for x in text.splitlines() if len(x) > 50]
    if len(lines) > 2 and len(set(lines)) / len(lines) < .7:
        flags.append('repeated_blocks')
    return flags


def extract_html(data, adapter):
    text = data.decode('utf-8-sig', errors='replace')
    dom = DOM(text)
    nodes = list(dom.root.walk())
    # bdlaws has a known law-body template; fallback is explicitly flagged.
    rows = [n for n in nodes if n.has('lineremoves')] if adapter == 'bdlaws' else []
    content_nodes = rows or [n for n in nodes if n.tag in ('article', 'main')]
    flags = []
    if not content_nodes:
        content_nodes = [n for n in nodes if n.tag == 'body'] or [dom.root]
        flags.append('generic_template_requires_review')
    segments = [];segment_roots=[]
    if rows:
        preamble = next((n for n in nodes if n.has('act-role-style')), None)
        if preamble:
            segments.append(dict(kind='preamble', label=None, heading=None, text=normalize(preamble.text()), locator='class:act-role-style'))
            segment_roots.append(preamble)
        for i, row in enumerate(rows, 1):
            details = next((n for n in row.walk() if n.has('txt-details')), row)
            heading = next((normalize(n.text()) for n in row.walk() if n.has('txt-head')), None)
            value = normalize(details.text())
            match = re.match(r'^\[?\s*([০-৯0-9]+[ক-হA-Za-z]?)\s*[।৷.]', value)
            segments.append(dict(kind='provision', label=match.group(1) if match else None, heading=heading,
                                 text=value, locator=f'class:lineremoves[{i}]/txt-details'))
            segment_roots.append(row)
    else:
        for i, n in enumerate(content_nodes, 1):
            # Preserve full structural context; do not split off exceptions by fixed token windows.
            segments.append(dict(kind='document_body', label=None, heading=None,
                                 text=normalize(n.text()), locator=f'{n.tag or "root"}[{i}]'))
            segment_roots.append(n)
    tables, notes, links = [], [], []
    roots = content_nodes if not rows else content_nodes + [dom.root]
    seen = set()
    for root in roots:
        for n in root.walk():
            if id(n) in seen:
                continue
            seen.add(id(n))
            if n.tag == 'table':
                cells = []
                for tr in (x for x in n.walk() if x.tag == 'tr'):
                    cells.append([dict(text=normalize(c.text()), header=c.tag == 'th', rowspan=c.attrs.get('rowspan', '1'), colspan=c.attrs.get('colspan', '1'))
                                  for c in tr.children if isinstance(c, Node) and c.tag in ('td', 'th')])
                tables.append(dict(locator=f'table[{len(tables)+1}]', rows=cells, verification='pending'))
            if n.has('footnote'):
                notes.append(dict(marker=normalize(n.text(True)), text=n.attrs.get('title'), anchor=n.attrs.get('id')))
            if n.tag == 'a' and n.attrs.get('href'):
                links.append(dict(href=n.attrs['href'], label=normalize(n.text()), rel=n.attrs.get('rel')))
    full = '\n\n'.join(s['text'] for s in segments if s['text'])
    title = next((normalize(n.text()) for n in nodes if n.tag == 'title'), None)
    from .structure import enrich_segments,language_runs,list_tree,table_geometry
    for table in tables:
        table['geometry']=table_geometry(table['rows'])
        if table['geometry']['flags']:flags.append('ambiguous_table_structure')
    for seg,root in zip(segments,segment_roots):
        seg['lists']=list_tree(root)
        seg['footnotes']=[dict(marker=normalize(n.text(True)),text=n.attrs.get('title'),anchor=n.attrs.get('id'),
                               parent_locator=seg['locator']) for n in root.walk() if n.has('footnote')]
        seg['headings']=[dict(level=n.tag,text=normalize(n.text())) for n in root.walk() if n.tag in ('h1','h2','h3','h4') or n.has('act-part-group') or n.has('act-chapter-group')]
    return dict(text=full, title=title, segments=enrich_segments(segments),tables=tables, notes=notes, links=links,
                language_manifestations=language_runs(dom.root),translation_relationship='unverified',
                quality_flags=sorted(set(flags + quality(full))), method='dom-' + adapter)


def extract_pdf(path):
    # Parsing occurs in a resource-limited child with no shell or document-controlled arguments.
    with tempfile.TemporaryFile() as output:
        isolated = ROOT / 'staging/legal_dataset/.venv/bin/python'
        interpreter = str(isolated) if isolated.exists() else sys.executable
        child = subprocess.Popen([interpreter, '-m', 'legal_dataset.pdf_worker', str(path)],
                                 stdout=output, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 45
        try:
            while child.poll() is None:
                from .resources import check_disk
                check_disk(path.parent.parent)
                if time.monotonic() > deadline or output.tell() > 50000000:
                    raise ValueError('pdf_parser_resource_limit')
                time.sleep(.1)
            if child.returncode:
                raise ValueError('pdf_parser_failed_or_resource_limit')
            output.seek(0)
            result = output.read(50000001)
            if len(result) > 50000000:
                raise ValueError('pdf_parser_output_limit')
            obj = json.loads(result)
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
    from .structure import page_views,paragraph_spans
    pages = page_views(obj['pages'])
    flags = ['pdf_layout_requires_review']
    if not obj.get('memory_cap_enforced'):
        flags.append('parser_memory_cap_unavailable_on_host')
    for p in pages:
        if p['requires_ocr']:
            flags.append('ocr_required')
        if p['rotation']:
            flags.append('rotated_page_requires_review')
        if p.get('legacy_font_suspected'):flags.append('legacy_font_requires_verified_mapping_or_ocr')
    segments = [dict(kind='page', label=str(p['number']), heading=None, text=p['text'], locator=f'page:{p["number"]}',
                     page_start=p['number'],page_end=p['number'],corpus_text=p['corpus_text']) for p in pages]
    text = '\n\n'.join(p['text'] for p in pages)
    return dict(text=text, title=None, segments=segments, tables=[], notes=[], links=[], pages=pages,
                cross_page_paragraphs=paragraph_spans(pages),
                quality_flags=sorted(set(flags + quality(text))), method='pypdf-native-pages', parser_dependency_version=obj['parser_dependency_version'])


def discover_links(source, listing, base):
    rows, seen = [], set()
    for link in listing['links']:
        href = link['href']
        if href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
            continue
        try:
            url = source.allows(urljoin(base, href))
        except ValueError:
            continue
        if url == base or url in seen:
            continue
        seen.add(url)
        label = link['label']
        document = bool(re.search(r'(?i)(\.pdf(?:\?|$)|act-(?:print|details|\d)|judgment|judgement|decision|gazette)', url))
        pagination = link.get('rel') == 'next' or bool(re.search(r'(?i)(?:[?&](?:page|offset)=|পরবর্তী|next|^\d+$)', label + ' ' + href))
        if document or pagination or source.adapter == 'bdcode':
            rows.append(dict(url=url, kind='document' if document else 'listing', label=label, metadata_status='unverified'))
    return rows


def extract_payload(root,artifact,adapter):
    from .policy import contained
    data=contained(root,artifact['path']).read_bytes()
    if len(data)!=artifact['bytes'] or digest(data)!=artifact['sha256']:raise ValueError('artifact_integrity_failure')
    if artifact['mime'] in ('text/html','application/xhtml+xml'):return extract_html(data,adapter)
    if artifact['mime']=='application/pdf':return extract_pdf(contained(root,artifact['path']))
    if artifact['mime']=='text/plain':
        text=data.decode('utf-8-sig',errors='replace')
        return dict(text=text,title=None,segments=[dict(kind='document_body',label=None,heading=None,text=text,locator='text:1')],
                    tables=[],notes=[],links=[],quality_flags=quality(text),method='utf8')
    raise ValueError('unsupported_media_type')


def run_extract(store, sources, source_id=None, artifact_id=None, force=False,workers=None,year=None):
    from concurrent.futures import ProcessPoolExecutor
    from contextlib import nullcontext
    from .resources import DEFAULTS,worker_count,check_disk
    settings={**DEFAULTS,**getattr(store,'settings',{})};started=time.monotonic()
    jobs=[];count=0
    for row in store.db.execute('SELECT * FROM artifacts ORDER BY id').fetchall():
        a=dict(row)
        if source_id and a['source_id']!=source_id or artifact_id and a['id']!=artifact_id:continue
        # Publication year must come from the persisted reviewed queue partition.
        # Do not guess it from URLs, case numbers, capture dates or legal wording.
        if year is not None and not store.db.execute('SELECT 1 FROM queue WHERE artifact_id=? AND year=?',(a['id'],year)).fetchone():continue
        if not force and store.db.execute('SELECT 1 FROM documents WHERE artifact_id=?',(a['id'],)).fetchone():
            store.artifact_bytes(a);continue
        jobs.append(a)
    if any(a['mime']=='application/pdf' for a in jobs):settings['worker_memory_mb']=1024
    number=worker_count(store.root,settings,workers) if jobs else 1
    executor=ProcessPoolExecutor(max_workers=number) if number>1 else None
    with executor if executor else nullcontext():
      for start in range(0,len(jobs),number):
        batch=jobs[start:start+number];futures=[]
        check_disk(store.root,settings['min_free_bytes'])
        if executor:
            futures=[executor.submit(extract_payload,store.root,a,sources[a['source_id']].adapter) for a in batch]
        for i,a in enumerate(batch):
          source=sources[a['source_id']]
          try:
            extracted=futures[i].result(timeout=60) if executor else extract_payload(store.root,a,source.adapter)
            if store.db.execute("SELECT 1 FROM queue WHERE artifact_id=? AND error='template_drift_requires_adapter_review'",(a['id'],)).fetchone():
                extracted['quality_flags']=sorted(set(extracted['quality_flags']+['template_drift_requires_adapter_review']))
            did = stable_id('doc', a['source_id'], a['url'], a['sha256'])
            doc = dict(schema_version=VERSION, id=did, artifact_id=a['id'], source_id=a['source_id'],
                       source_url=a['url'], source_sha256=a['sha256'], retrieved_at=a['retrieved_at'],
                       manifestation_id=stable_id('manifestation', a['source_id'], a['url']), revision_id=a['sha256'],
                       canonical_legal_id=None, official_identifier=None, court_id=None, case_id=None, decision_id=None,
                       document_type='unclassified', edition='unknown', jurisdiction=source.jurisdiction,
                       publication_date=None, decision_date=None, commencement_date=None, repeal_date=None,
                       valid_from=None, valid_to=None, interval_verified=False, open_ended_verified=False,
                       legal_status='unknown', language=language(extracted['text']), split_group=None, split=None,
                       inherited_split=None, case_family_id=None, duplicate_group=None,
                       provenance_class='source_extracted', generation_method=extracted['method'], parser_version=VERSION+'-extract2',parser_code_hash=PARSER_CODE_HASH,
                       factual_verification='pending', editorial_status='pending', privacy_status='pending', safety_status='pending',
                       rights_status=source.rights['status'], license=source.rights.get('license'),
                       heldout_check='pending', excluded_from_training=True, **extracted)
            store.save_document(doc, 'extracted')
            with store.db:
                store.db.execute('DELETE FROM segments WHERE document_id=?', (did,))
                for i, seg in enumerate(doc['segments']):
                    seg['id'] = stable_id('seg', did, i, seg['text'])
                    for child in seg.get('children',[]):
                        child['id']=stable_id('struct',seg['id'],child['start'],child['end']);child['parent_segment_id']=seg['id']
                    store.db.execute('INSERT OR REPLACE INTO segments VALUES(?,?,?,?)', (seg['id'], did, i, json.dumps(seg, ensure_ascii=False)))
            store.save_document(doc, 'extracted')
            store.event('extract', 'extracted', source.source_id, did)
            count += 1
          except (ValueError, OSError, subprocess.TimeoutExpired, TimeoutError, json.JSONDecodeError):
            store.event('extract', 'parser_failure', source.source_id, a['id'])
    store.measure('extract',count,time.monotonic()-started,source_id)
    return count


def run_normalize(store, source_id=None):
    count = 0;started=time.monotonic();pending=[];segment_updates=[];batch_bytes=0
    for doc in store.documents(source_id):
        original = doc['text'] if doc.get('redaction_events') else doc.get('original_text', doc['text'])
        doc.setdefault('original_text', original)
        doc['text'] = normalize(original)
        doc['content_hash'] = digest(doc['text'])
        doc['normalizer_version'] = VERSION
        doc['language'] = language(doc['text'])
        doc['quality_flags'] = sorted(set(doc['quality_flags'] + quality(doc['text'])))
        for seg in doc['segments']:
            seg.setdefault('original_text', seg['text'])
            seg['text'] = normalize(seg['text'] if seg.get('pre_redaction_text') is not None else seg['original_text'])
            segment_updates.append((json.dumps(seg,ensure_ascii=False),seg['id']))
        pending.append(doc)
        batch_bytes+=len(doc['text'].encode('utf-8'))*8
        if len(pending)>=10 or batch_bytes>=getattr(store,'settings',{}).get('worker_memory_mb',512)*1024**2//4:
            with store.db:store.db.executemany('UPDATE segments SET data=? WHERE id=?',segment_updates)
            store.save_batch(pending,'normalized');pending=[];segment_updates=[];batch_bytes=0
        count += 1
    with store.db:store.db.executemany('UPDATE segments SET data=? WHERE id=?',segment_updates)
    store.save_batch(pending,'normalized')
    store.measure('normalize',count,time.monotonic()-started,source_id)
    return count
