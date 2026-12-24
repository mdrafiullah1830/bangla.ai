#!/usr/bin/env python3
"""Mechanical integrity checks, not independent legal/editorial verification."""
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parents[2]
out=root/'staging/constitution'
def load(name): return [json.loads(x) for x in (out/name).read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
protected=json.loads((out/'protected_hashes.json').read_text())
changed=[p for p,h in protected.items() if not (root/p).exists() or sha(root/p)!=h]
assert not changed,changed
for f in json.loads((out/'source_manifest.json').read_text())['files']:
    assert sha(root/f['path'])==f['sha256'],f['path']
docs=load('documents.jsonl');qa=load('sft_candidates.jsonl');chunks=load('retrieval_candidates.jsonl')
by_id={r['id']:r for r in docs}
for r in qa:
    assert r['evidence_text']==by_id[r['document_id']]['text']
    assert r['answer'].endswith(r['evidence_text'])
    assert r['messages'][-1]['content']==r['answer']
    assert r['question'] in r['messages'][1]['content']
for r in chunks: assert r['text'] in by_id[r['document_id']]['text']
for rows in [docs,qa,chunks]:
    assert len({r['id'] for r in rows})==len(rows)
    for r in rows:
        assert r['excluded_from_training'] is True and r['license']=='needs_review'
        assert r['split'] is None and r['split_group']=='SRC-004'
        assert '\ufffd' not in r.get('text',r.get('answer',''))
assert not (root/'snapshots/SRC-004-constitution-bn-2018.pdf').exists()
# Fixed source sentinels catch accidental garbling/removal, beyond character counts.
assert 'প্রজাতন্ত্রের রাষ্ট্রভাষা বাংলা' in next(r['text'] for r in docs if r.get('article_number')=='৩')
assert 'সকল নাগরিক আইনের দৃষ্টিতে সমান' in next(r['text'] for r in docs if r.get('article_number')=='২৭')
assert 'বাংলা পাঠ প্রাধান্য পাইবে' in docs[-1]['text']
expanded=load('sft_expanded_candidates.jsonl'); schedules=load('schedule_documents.jsonl')
for r in expanded:
    assert r['excluded_from_training'] is True and r['license']=='needs_review'
    assert r['split'] is None and r['split_group']=='SRC-004'
    assert r['current_operative_law_verified'] is False
    assert r['messages'][-1]['content']==r['answer']
    if r.get('document_id'):
        assert r['evidence_text']==by_id[r['document_id']]['text']
        assert r['evidence_text'] in r['answer']
    for ref in r.get('evidence_refs',[]):
        assert ref['text']==by_id[ref['document_id']]['text']
        assert ref['text'] in r['answer']
assert len({r['id'] for r in expanded})==len(expanded)
assert len({r['question'] for r in expanded})==len(expanded)
assert len(schedules)==18
manifest=json.loads((out/'font_recovery/manifest.json').read_text())
assert manifest['source_sha256']==sha(out/'source/schedules-official.pdf')
for r,m in zip(schedules,manifest['pages']):
    p=out/f"font_recovery/page-{r['pdf_page']:02}.corrected.txt"
    assert r['text']==p.read_text() and sha(p)==m['corrected_sha256']==r['content_hash']
    raw=(out/f"font_recovery/page-{r['pdf_page']:02}.converted.txt").read_text()
    for edit in json.loads((out/'schedule_corrections.json').read_text()):
        if edit['page']==r['pdf_page']:
            assert raw.count(edit['before'])==edit['count']
            raw=raw.replace(edit['before'],edit['after'])
    assert raw==r['text']
    assert r['excluded_from_training'] is True and r['current_operative_law_verified'] is False
    assert not any(0xe000<=ord(c)<=0xf8ff or c=='\ufffd' for c in r['text'])
    assert m['automated_visual_review']['page']==r['pdf_page']
for f in json.loads((out/'review_sources/manifest.json').read_text())['files']:
    assert sha(root/f['path'])==f['sha256']
vendor=out/'vendor'
for name,h in json.loads((vendor/'manifest.json').read_text())['files'].items():
    assert sha(vendor/name)==h
assert 'court_judgment_requires_version_review' in next(r for r in docs if r.get('article_number')=='৪৪')['legal_review_flags']
full=(root/'snapshots/constitution-bn-with-schedules.txt').read_text()
assert (root/'snapshots/constitution-bn.txt').read_text() in full
assert (out/'schedules-corrected.txt').read_text() in full
probes=load('diagnostic_probes.jsonl')
assert not {r['question'] for r in probes}&{r['question'] for r in expanded+qa}
for p in probes:
    assert p['split'] is None and p['split_group']=='SRC-004' and p['excluded_from_training']
    assert p['context']==by_id[p['document_id']]['text']
    assert all(f in p['context'] for f in p['required_source_fragments'])
report=dict(result='PASS',protected_files_unchanged=len(protected),source_hashes_verified=6,
    evidence_linked_sft_seed=len(qa),expanded_sft_candidates=len(expanded),evidence_linked_retrieval=len(chunks),
    schedule_pages=len(schedules),automated_page_reviews=len(manifest['pages']),diagnostic_probes=len(probes),training_eligible=0,
    limitations='Mechanical checks and automated image comparison; independent legal, transcription and rights review pending. No model accuracy or improvement measured.')
(out/'integrity_report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
