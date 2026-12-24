"""Independent rights, privacy, safety, provenance, temporal and split gates."""
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from .extract import normalize, quality
from .legal import graph_errors, validate_entity
from .policy import ROOT, VERSION, atomic, digest, now, stable_id

DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
CONTACT = re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?<!\w)(?:\+?[০-৯0-9][\s().-]*){9,}(?!\w)')
SENSITIVE = re.compile(r'(?i)\b(?:minor|child victim|protected witness|sexual assault|rape victim|suicide method)\b|শিশু ভুক্তভোগী|ধর্ষণ|সাক্ষীর পরিচয়|আত্মহত্যার পদ্ধতি')
ADDRESS = re.compile(r'(?i)\b(?:home address|national id|passport no|date of birth)\b|বাসার ঠিকানা|জাতীয় পরিচয়পত্র|জন্মতারিখ')


def privacy_safety(text):
    flags = []
    if CONTACT.search(text):
        flags.append('possible_personal_contact_or_identifier')
    if ADDRESS.search(text):
        flags.append('possible_private_attributes')
    if SENSITIVE.search(text):
        flags.append('sensitive_context_requires_specialist_review')
    return flags


def redact(text, spans, case_id):
    """Explicit reviewed spans only; consistent case-local roles without global identity links."""
    if not case_id:
        raise ValueError('case_local_scope_required')
    previous = len(text)
    counts = Counter()
    result = text
    for span in sorted(spans, key=lambda x: x['start'], reverse=True):
        start, end = span['start'], span['end']
        if not (type(start) is int and type(end) is int and 0 <= start < end <= previous):
            raise ValueError('invalid_or_overlapping_redaction')
        if span['category'] not in ('private_name', 'contact', 'identifier', 'address', 'protected_identity', 'sensitive_detail'):
            raise ValueError('invalid_redaction_category')
        role = span.get('role', 'PRIVATE')
        if not re.fullmatch('[A-Z_]{2,30}[0-9]{0,3}', role):
            raise ValueError('invalid_role_label')
        replacement = '[' + role + '-' + digest(case_id)[:6] + ']'
        result = result[:start] + replacement + result[end:]
        counts[span['category']] += 1
        previous = start
    return result, dict(counts)


def existing_indexes(store, root=ROOT):
    """Import split/heldout metadata read-only. Never overwrite a prior source assignment."""
    inherited, conflicts, scanned = {}, [], 0
    group_claims=defaultdict(set)
    paths = []
    for folder in ('corpus', 'instructions', 'evaluation'):
        paths.extend(sorted((root / folder).glob('*.jsonl')))
    # Fingerprinted job inputs carry the trusted, inherited source splits.
    paths.extend(sorted((root / 'staging/parallel/jobs').glob('*/input.json')))
    records = []
    for p in paths:
        if p.suffix == '.jsonl':
            with p.open(encoding='utf-8') as f:
                for line in f:
                    if line.strip():
                        records.append((json.loads(line), p.parts[-2] == 'evaluation'))
        else:
            obj = json.loads(p.read_text())
            # Structure is inspected recursively, but only explicit split/group/hash fields used.
            def walk(x):
                if isinstance(x, dict):
                    if any(k in x for k in ('split_group', 'source_url', 'content_hash')):
                        yield x
                    for v in x.values():
                        yield from walk(v)
                elif isinstance(x, list):
                    for v in x:
                        yield from walk(v)
            records.extend((r, False) for r in walk(obj))
    with store.db:
        for r, evaluation in records:
            scanned += 1
            group = r.get('split_group')
            split = r.get('split') or r.get('inherited_split')
            if group and split in ('train', 'validation', 'test'):
                group_claims[group].add(split)
            if evaluation:
                for key in ('source_id', 'source_url', 'split_group', 'content_hash'):
                    if r.get(key):
                        store.db.execute('INSERT OR IGNORE INTO heldout VALUES(?,?)', (key, str(r[key])))
        for group,claims in group_claims.items():
            if len(claims)>1:
                conflicts.append(dict(group_hash=digest(group),rule='inherited_split_conflict',claimed_splits=sorted(claims)))
                # Remove only this new pipeline's earlier provisional index, never any source record.
                store.db.execute("DELETE FROM splits WHERE group_id=? AND origin='inherited_read_only'",(group,))
            else:
                inherited[group]=next(iter(claims))
        for group, split in inherited.items():
            old = store.db.execute('SELECT split FROM splits WHERE group_id=?', (group,)).fetchone()
            if old and old[0] != split:
                conflicts.append(dict(group_hash=digest(group), rule='persisted_split_conflict'))
            else:
                store.db.execute('INSERT OR IGNORE INTO splits VALUES(?,?,?)', (group, split, 'inherited_read_only'))
        store.db.execute("INSERT OR REPLACE INTO meta VALUES('inherited_index_ready','true')")
        store.db.execute("INSERT OR REPLACE INTO meta VALUES('inherited_index_conflicts',?)", (json.dumps(conflicts),))
    return dict(records_scanned=scanned, inherited_groups=len(inherited), conflicts=conflicts,
                heldout_keys=store.db.execute('SELECT count(*) FROM heldout').fetchone()[0])


def assign_splits(store, settings):
    if not store.db.execute("SELECT value FROM meta WHERE key='inherited_index_ready'").fetchone():
        raise ValueError('inherited_split_index_required')
    conflicts = store.db.execute("SELECT value FROM meta WHERE key='inherited_index_conflicts'").fetchone()
    if conflicts and json.loads(conflicts[0]):
        raise ValueError('inherited_split_conflicts_require_review')
    docs = list(store.documents())
    hashes, groups = defaultdict(set), defaultdict(set)
    for doc in docs:
        if doc.get('split_group'):
            groups[doc['split_group']].add(doc['id'])
        hashes[doc.get('content_hash', digest(normalize(doc['text'])))].add(doc.get('split_group') or doc['manifestation_id'])
    duplicate_conflicts = {h for h, gs in hashes.items() if len(gs) > 1}
    assigned = 0
    for doc in docs:
        h = doc.get('content_hash', digest(normalize(doc['text'])))
        # Unresolved identities and near-duplicate clustering require review before new splits.
        group = doc.get('case_family_id') or doc.get('duplicate_group') or doc.get('split_group')
        doc['heldout_check'] = 'clear'
        for key in ('source_id', 'source_url', 'split_group', 'content_hash'):
            values = [doc.get(key)]
            if key == 'source_id':
                values.append(doc.get('original_source_id'))
            for value in values:
                if value and store.db.execute('SELECT 1 FROM heldout WHERE kind=? AND value=?', (key, str(value))).fetchone():
                    doc['heldout_check'] = 'excluded'
        if h in duplicate_conflicts:
            doc['split_status'] = 'duplicate_groups_need_review'
        elif not group:
            doc['split_status'] = 'source_group_unresolved'
        else:
            row = store.db.execute('SELECT split FROM splits WHERE group_id=?', (group,)).fetchone()
            inherited = doc.get('inherited_split')
            if inherited and row and inherited != row[0]:
                raise ValueError('inherited_split_change_forbidden')
            if row:
                split = row[0]
            elif inherited:
                if inherited not in ('train', 'validation', 'test'):
                    raise ValueError('invalid_inherited_split')
                split = inherited
            elif doc.get('grouping_review') == 'approved':
                x = int(digest(settings['split_seed'] + ':' + group)[:8], 16) / 2 ** 32
                a, b, _ = settings['split_ratios']
                split = 'train' if x < a else 'validation' if x < a + b else 'test'
            else:
                doc['split_status'] = 'grouping_review_required'
                store.save_document(doc, 'split_checked')
                continue
            with store.db:
                store.db.execute('INSERT OR IGNORE INTO splits VALUES(?,?,?)', (group, split, 'inherited' if inherited else 'deterministic'))
            doc['split_group'], doc['split'], doc['split_status'] = group, split, 'assigned'
            assigned += 1
        store.save_document(doc, 'split_checked')
    return assigned


def validate_document(doc, source, store=None):
    errors = []
    required = {'schema_version', 'id', 'source_id', 'source_url', 'artifact_id', 'revision_id', 'manifestation_id',
                'text', 'segments', 'document_type', 'language', 'quality_flags', 'factual_verification', 'privacy_status',
                'safety_status', 'editorial_status', 'excluded_from_training'}
    if not required.issubset(doc) or doc.get('schema_version') != VERSION:
        return ['schema_missing_or_wrong_version']
    from .schema import valid
    if not valid('document', doc):
        return ['document_json_schema_failed']
    if type(doc['text']) is not str or not doc['text'].strip() or type(doc['segments']) is not list:
        errors.append('invalid_text_or_segments')
        return errors
    if not source or not source.export_allowed():
        errors.append('source_rights_not_approved_for_training_and_redistribution')
    if source:
        try:
            source.allows(doc['source_url'])
        except ValueError:
            errors.append('source_url_outside_policy')
    if doc.get('rights_status') != 'approved':
        errors.append('record_rights_not_approved')
    # Review claims require attestation tied to this exact revision; boolean self-labels are insufficient.
    reviews = doc.get('reviews', {})
    for field in ('factual_verification', 'editorial_status', 'privacy_status', 'safety_status'):
        review = reviews.get(field, {})
        allowed_category = ('qualified_legal',) if field in ('factual_verification', 'editorial_status') else ('qualified_privacy', 'qualified_safety', 'qualified_legal')
        if (doc.get(field) != 'approved' or review.get('outcome') != 'accept' or not review.get('reviewer_id') or
                review.get('reviewer_category') not in allowed_category or review.get('revision_id') != doc['revision_id'] or
                review.get('content_hash') != doc.get('content_hash') or
                not review.get('evidence') or not review.get('reviewed_at')):
            errors.append(field + '_pending')
    if doc.get('excluded_from_training') is not False:
        errors.append('training_exclusion_active')
    if doc.get('heldout_check') != 'clear':
        errors.append('heldout_not_cleared')
    if doc.get('split') not in ('train', 'validation', 'test') or not doc.get('split_group'):
        errors.append('split_unassigned')
    if doc.get('inherited_split') and doc.get('inherited_split') != doc.get('split'):
        errors.append('inherited_split_changed')
    if doc.get('critical_conflicts'):
        errors.append('unresolved_critical_conflict')
    if doc.get('document_type') not in ('constitution', 'law', 'ordinance', 'rule', 'regulation', 'notification', 'judgment', 'order', 'gazette', 'statistic', 'term', 'procedure'):
        errors.append('unclassified_document')
    if not doc.get('canonical_legal_id'):
        errors.append('legal_identity_unresolved')
    if doc.get('content_hash') != digest(doc['text']):
        errors.append('normalized_hash_mismatch')
    thresholds=(getattr(store,'settings',{}).get('quality_thresholds') if store else None) or {'default':{'min_chars':80,'max_symbol_ratio':.4,'min_ocr_confidence':90}}
    threshold=thresholds.get(doc['document_type'],thresholds['default'])
    if (quality(doc['text']) or doc.get('quality_flags') or len(doc['text'])<threshold['min_chars'] or
            sum(not c.isalnum() and not c.isspace() for c in doc['text'])/max(1,len(doc['text']))>threshold['max_symbol_ratio'] or
            doc.get('ocr_confidence') is not None and doc['ocr_confidence']<threshold['min_ocr_confidence']):
        errors.append('extraction_quality_requires_review')
    if doc.get('reidentification_review_required'):errors.append('linked_attribute_privacy_review_required')
    if any(s.get('corpus_text',s['text'])!=s['text'] for s in doc['segments']):
        from .structure import corpus_view_hash
        if doc.get('reviews',{}).get('editorial_status',{}).get('corpus_view_hash')!=corpus_view_hash(doc):
            errors.append('corpus_view_review_required')
        if any(normalize(line) not in normalize(s['text']) for s in doc['segments']
               for line in s.get('corpus_text',s['text']).splitlines() if normalize(line)):
            errors.append('corpus_view_contains_unsupported_text')
    errors.extend(privacy_safety(doc['text']))
    ids = set()
    for seg in doc['segments']:
        if (not isinstance(seg, dict) or not seg.get('id') or seg.get('id') in ids or
                not seg.get('locator') or not isinstance(seg.get('text'), str) or not seg['text'] or
                normalize(seg['text']) not in normalize(doc['text'])):
            errors.append('invalid_segment_evidence')
        ids.add(seg.get('id'))
    for key in ('publication_date', 'decision_date', 'commencement_date', 'repeal_date', 'valid_from', 'valid_to'):
        if doc.get(key):
            try:
                d = date.fromisoformat(doc[key])
                if key in ('publication_date', 'decision_date') and d > date.today():
                    errors.append('future_publication_or_decision')
            except (ValueError, TypeError):
                errors.append('invalid_' + key)
    if doc.get('valid_from') and doc.get('valid_to') and doc['valid_from'] >= doc['valid_to']:
        errors.append('invalid_valid_interval')
    if store:
        artifact = store.db.execute('SELECT * FROM artifacts WHERE id=?', (doc['artifact_id'],)).fetchone()
        try:
            if not artifact or artifact['sha256'] != doc['source_sha256']:
                raise ValueError('artifact_missing')
            store.artifact_bytes(artifact)
        except (OSError, ValueError):
            errors.append('artifact_integrity_failure')
        if doc.get('split_group'):
            row = store.db.execute('SELECT split FROM splits WHERE group_id=?', (doc['split_group'],)).fetchone()
            if not row or row[0] != doc.get('split'):
                errors.append('split_registry_mismatch')
        for key in ('source_url', 'source_id', 'split_group', 'content_hash'):
            value = doc.get(key)
            if value and store.db.execute('SELECT 1 FROM heldout WHERE kind=? AND value=?', (key, value)).fetchone():
                errors.append('heldout_overlap')
    return sorted(set(errors))


def validate_all(store, sources):
    failures, eligible, split_hashes = [], [], defaultdict(set)
    all_docs = {d['id']: d for d in store.documents()}
    for doc in all_docs.values():
        errors = validate_document(doc, sources.get(doc['source_id']), store)
        if doc.get('content_hash') and doc.get('split'):
            split_hashes[doc['content_hash']].add(doc['split'])
        if errors:
            failures.append(dict(id=doc['id'], rules=errors, next_action='Review the exact source revision and resolve each independent gate.'))
        else:
            eligible.append(doc['id'])
    leaks = [h for h, splits in split_hashes.items() if len(splits) > 1]
    entities=[];invalid_annotations=[]
    for row in store.db.execute('SELECT * FROM annotations ORDER BY id'):
        entity = json.loads(row['data'])
        if 'entity_type' in entity:
            try:
                validate_entity(entity, all_docs)
            except (ValueError, TypeError, KeyError):
                invalid_annotations.append(row['id'])
                failures.append(dict(id=row['id'], rules=['annotation_evidence_invalid'], next_action='Correct schema and verify source spans.'))
            else:
                entities.append(entity)
    relationships=graph_errors(entities,all_docs)
    from .similarity import overlap_audit
    overlaps=overlap_audit(all_docs.values())
    audit = store.audit()
    report = dict(schema_version=VERSION, created_at=now(), documents=len(all_docs), eligible=len(eligible),
                  eligible_ids=eligible, failures=failures, invalid_annotation_ids=invalid_annotations,
                  cross_split_hashes=leaks, entity_graph_errors=relationships, integrity=audit,
                  overlap_audit=overlaps,
                  release_ready=bool(eligible) and not failures and not leaks and not relationships and not overlaps['near_duplicate_cross_split'] and audit['valid'],
                  semantic_verification='not_performed_by_this_validator', expert_review='requires_revision_bound_attestations')
    atomic(store.root / 'reports/validation.json', report)
    # Metadata only: no restricted excerpts in review queues.
    atomic(store.root / 'quarantine/reasons.jsonl', ''.join(json.dumps(x) + '\n' for x in failures))
    return report
