"""Immutable eligible-only releases, checksums and lexical retrieval."""
import json
import os
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

from .policy import VERSION, atomic, contained, digest, now
from .quality import privacy_safety, validate_all, validate_document


def export_content_flags(value,key=None):
    if isinstance(value,dict):
        return [flag for k,v in value.items() for flag in export_content_flags(v,k)]
    if isinstance(value,list):
        return [flag for v in value for flag in export_content_flags(v,key)]
    if not isinstance(value,str):
        return []
    if key in ('source_sha256','content_hash','revision_id','sha256','source_revision') and re.fullmatch('[0-9a-f]{64}',value):
        return []
    if key in ('retrieved_at','reviewed_at','created_at','publication_date','decision_date','commencement_date','valid_from','valid_to'):
        try:
            datetime.fromisoformat(value)
            return []
        except ValueError:
            pass
    return privacy_safety(value)


def check_release(path):
    path = Path(path)
    manifest = json.loads((path / 'manifest.json').read_text())
    errors = []
    expected = {'manifest.json'}
    for f in manifest['files']:
        try:
            p = contained(path, f['path'])
            expected.add(f['path'])
            data = p.read_bytes()
            if digest(data) != f['sha256'] or len(data) != f['bytes']:
                errors.append('checksum_mismatch')
        except (OSError, ValueError):
            errors.append('missing_or_unsafe_file')
    actual = {str(p.relative_to(path)) for p in path.rglob('*') if p.is_file()}
    if actual != expected:
        errors.append('unmanifested_files')
    return dict(valid=not errors, errors=sorted(set(errors)), release_id=manifest['release_id'])


def export(store, sources, version):
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9._-]{0,63}', version):
        raise ValueError('invalid_release_version')
    validation = validate_all(store, sources)
    if validation['invalid_annotation_ids']:
        raise ValueError('annotation_validation_failure')
    if (not validation['integrity']['valid'] or validation['cross_split_hashes'] or validation['entity_graph_errors'] or
            validation['overlap_audit']['near_duplicate_cross_split']):
        raise ValueError('integrity_or_split_failure')
    from .resources import DEFAULTS,check_disk
    settings={**DEFAULTS,**getattr(store,'settings',{})}
    options={k:settings[k] for k in ('output_formats','languages','shard_segments')}
    target = contained(store.root, 'releases/' + version)
    if target.exists():
        checked = check_release(target)
        if not checked['valid']:
            raise ValueError('existing_release_corrupt')
        old=json.loads((target/'manifest.json').read_text())
        if old.get('export_options')!=options:raise ValueError('immutable_release_options_differ')
        return dict(status='existing_immutable_release', **checked)
    eligible = set(validation['eligible_ids'])
    docs=[]
    # Inspect source permission using separate DB columns before loading any text for export.
    for row in store.db.execute('SELECT id,source_id FROM documents ORDER BY id').fetchall():
        source=sources[row['source_id']]
        if not source.export_allowed() or row['id'] not in eligible:
            continue
        raw=store.db.execute('SELECT data FROM documents WHERE id=?',(row['id'],)).fetchone()[0]
        doc=json.loads(raw)
        if doc['language'] not in settings['languages']:continue
        if validate_document(doc,source,store):
            raise ValueError('eligibility_changed_before_export')
        docs.append(doc)
    if not docs:
        result=dict(status='blocked',reason='no_eligible_records',training_records=0,release_created=False)
        atomic(store.root/'reports/export_attempt.json',result)
        return result
    temp=contained(store.root,'releases/.partial-'+version)
    if temp.exists():
        # Never silently remove partial work; verify/clean it explicitly before another export.
        raise ValueError('partial_export_exists_review_required')
    temp.mkdir(mode=0o700)
    files=[]
    def write(name,content,records=None):
        check_disk(store.root,settings['min_free_bytes'])
        scan=([json.loads(line) for line in content.splitlines() if line] if name.endswith('.jsonl') else content)
        if export_content_flags(scan):
            raise ValueError('export_metadata_or_text_privacy_safety_failure')
        p=contained(temp,name)
        atomic(p,content)
        data=p.read_bytes()
        files.append(dict(path=name,sha256=digest(data),bytes=len(data),records=records))
    def lines(rows):
        return ''.join(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n' for x in rows)
    sidecars=[]
    buckets={}
    for d in docs:
        partition='judgments' if d['document_type'] in ('judgment','order') else 'statistics' if d['document_type']=='statistic' else 'laws'
        record={k:d.get(k) for k in ('id','canonical_legal_id','manifestation_id','document_type','edition','legal_status','jurisdiction','language','text',
                                   'source_id','source_url','source_sha256','revision_id','retrieved_at','publication_date','decision_date',
                                   'commencement_date','valid_from','valid_to','interval_verified','open_ended_verified',
                                   'content_hash','split_group','split','license','rights_status','reviews','modification_notice','redaction_events')}
        record.update(schema_version=VERSION,excluded_from_training=False)
        if any(s.get('corpus_text',s['text'])!=s['text'] for s in d['segments']):
            record['source_normalized_hash']=d['content_hash']
            record['text']='\n\n'.join(s.get('corpus_text',s['text']) for s in d['segments'])
            record['content_hash']=digest(record['text'])
            record['modification_notice']='Approved repetitive page header/footer removal; exact evidence remains in the retained source revision.'
        buckets.setdefault(partition,[]).append(record)
        source=sources[d['source_id']]
        for seg in d['segments']:
            sidecars.append(dict(chunk_id=seg['id'],document_id=d['id'],parent_context=d['id'],text=seg.get('corpus_text',seg['text']),locator=seg['locator'],
                                 source_url=d['source_url'],language=d['language'],jurisdiction=d['jurisdiction'],
                                 valid_from=d.get('valid_from'),valid_to=d.get('valid_to'),interval_verified=d.get('interval_verified'),
                                 open_ended_verified=d.get('open_ended_verified'),legal_status=d['legal_status'],edition=d['edition'],
                                 split=d['split'],split_group=d['split_group'],license=source.rights['license'],attribution=source.rights['attribution']))
    for partition,rows in sorted(buckets.items()):
        if 'jsonl' in settings['output_formats']:write(partition+'.jsonl',lines(rows),len(rows))
    # Chunk at legal structural boundaries; shards never split a segment's exceptions away.
    size=settings['shard_segments']
    for start in range(0,len(sidecars),size):
        chunks=sidecars[start:start+size]
        stem=f'pretraining-{start//size:05}'
        if 'text' in settings['output_formats']:
            write(stem+'.txt',''.join('<LEGAL_DOCUMENT>\n'+r['text']+'\n</LEGAL_DOCUMENT>\n' for r in chunks),len(chunks))
        write(stem+'.jsonl',lines([{k:v for k,v in r.items() if k!='text'} for r in chunks]),len(chunks))
    write('rag.jsonl',lines(sidecars),len(sidecars))
    approved_entities=[]
    for row in store.db.execute('SELECT document_id,data FROM annotations ORDER BY id'):
        if row['document_id'] not in eligible:
            continue
        e=json.loads(row['data'])
        if (e.get('entity_type') and e.get('review_status')=='accept' and e.get('reviewer_category')=='qualified_legal' and
                all(ev['document_id'] in eligible for ev in e.get('evidence',[]))):
            approved_entities.append(e)
    for kind in sorted({e['entity_type'] for e in approved_entities}):
        subset=[e for e in approved_entities if e['entity_type']==kind]
        write('entities-'+kind+'.jsonl',lines(subset),len(subset))
    write('coverage.json',dict(documents=len(docs),known_inventory=None,nationwide_complete=False))
    write('quality.json',dict(eligible_documents=len(docs),excluded_documents=validation['documents']-len(docs),expert_claims_require_source_review=True))
    write('ATTRIBUTION.json',[dict(source_id=sid,**sources[sid].rights) for sid in sorted({d['source_id'] for d in docs})])
    write('DATASET_CARD.md','# Reviewed legal corpus subset\n\nGeneral legal-language research only. Not a complete nationwide inventory, individualized legal advice or a certification of current law. Inspect source revisions, legal dates, rights and review attestations in the sidecars. No training is launched.\n')
    exported={r['id']:r for rows in buckets.values() for r in rows}
    record_index=[dict(id=d['id'],key=d['manifestation_id'],revision=d['revision_id'],content_hash=exported[d['id']]['content_hash'],
                       record_hash=digest(json.dumps(exported[d['id']],ensure_ascii=False,sort_keys=True))) for d in docs]
    previous=[]
    for folder in (store.root/'releases').iterdir():
        if folder.is_dir() and not folder.name.startswith('.') and (folder/'manifest.json').exists():
            if not check_release(folder)['valid']:raise ValueError('previous_release_integrity_failure')
            previous.append(json.loads((folder/'manifest.json').read_text()))
    before=max(previous,key=lambda m:(m['created_at'],m['release_id'])) if previous else None
    old_index={r['key']:r for r in before.get('record_index',[])} if before else {}
    new_index={r['key']:r for r in record_index}
    diff=dict(previous_release=before['release_id'] if before else None,
              added=sorted(new_index[k]['id'] for k in new_index.keys()-old_index.keys()),
              removed=sorted(old_index[k]['id'] for k in old_index.keys()-new_index.keys()),
              changed=sorted(new_index[k]['id'] for k in new_index.keys()&old_index.keys() if new_index[k]!=old_index[k]),
              excluded=sorted(f['id'] for f in validation['failures']))
    old_files={f['path']:f['sha256'] for f in before['files']} if before else {}
    diff['changed_files']=sorted(f['path'] for f in files if old_files.get(f['path'])!=f['sha256'])
    write('diff.json',diff)
    manifest=dict(schema_version=VERSION,release_id=version,created_at=now(),documents=len(docs),chunks=len(sidecars),
                  export_options=options,record_index=record_index,
                  input_revisions=sorted(d['revision_id'] for d in docs),files=sorted(files,key=lambda f:f['path']),
                  eligible_only=True,release_ready=True,nationwide_complete=False)
    atomic(temp/'manifest.json',manifest)
    checked=check_release(temp)
    if not checked['valid']:
        raise ValueError('release_integrity_failed')
    temp.replace(target)
    store.event('export','release_created',item_id=version)
    return dict(status='created',release_id=version,documents=len(docs),chunks=len(sidecars),path=str(target))


def rag_query(path, query, jurisdiction=None, as_of=None, language=None, limit=5):
    if not query.strip() or len(query)>2000 or not 1<=limit<=20:
        raise ValueError('invalid_retrieval_query')
    if not check_release(path)['valid']:
        raise ValueError('release_integrity_failure')
    manifest=json.loads((Path(path)/'manifest.json').read_text())
    if manifest.get('eligible_only') is not True or manifest.get('release_ready') is not True:
        raise ValueError('release_not_approved')
    words=set(re.findall(r'\w+',query.casefold()))
    results=[]
    for line in (Path(path)/'rag.jsonl').read_text().splitlines():
        r=json.loads(line)
        if jurisdiction and r['jurisdiction']!=jurisdiction or language and r['language']!=language:
            continue
        if as_of:
            from datetime import date
            date.fromisoformat(as_of)
            if (not r['interval_verified'] or not r.get('valid_from') or
                    (not r.get('valid_to') and not r.get('open_ended_verified')) or
                    r['valid_from']>as_of or r.get('valid_to') and as_of>=r['valid_to']):
                continue
        score=len(words & set(re.findall(r'\w+',r['text'].casefold())))
        if score:
            results.append(dict(score=score,**r))
    results.sort(key=lambda r:(-r['score'],r['chunk_id']))
    return dict(status='found' if results else 'insufficient_evidence',results=results[:limit],query_date=as_of,
                current_law_verified=bool(as_of and results),ranking='exact_lexical_overlap',conflicts='unresolved_critical_conflicts_excluded_at_export')
