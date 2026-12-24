"""Apply operator-selected source spans to internal candidates, preserving raw evidence."""
import json

from .policy import digest, now
from .quality import privacy_safety, redact


def minimize(store,items):
    docs={d['id']:d for d in store.documents()}
    plans=[]
    if not isinstance(items,list):
        raise ValueError('redaction_file_must_be_array')
    for item in items:
        if set(item)!={'document_id','revision_id','content_hash','case_scope','segments'} or item['document_id'] not in docs:
            raise ValueError('invalid_redaction_schema')
        d=docs[item['document_id']]
        if d['revision_id']!=item['revision_id'] or d.get('content_hash')!=item['content_hash']:
            raise ValueError('redaction_input_revision_mismatch')
        segments={s['id']:s for s in d['segments']};changes=[]
        for target in item['segments']:
            if set(target)!={'segment_id','spans'} or target['segment_id'] not in segments:
                raise ValueError('redaction_segment_missing')
            seg=segments[target['segment_id']]
            result,counts=redact(seg['text'],target['spans'],item['case_scope'])
            changes.append((seg,result,counts))
        plans.append((d,changes))
    for d,changes in plans:
        summary=[]
        for seg,result,counts in changes:
            seg.setdefault('pre_redaction_text',seg['text'])
            seg['text']=result
            summary.append(dict(segment_id=seg['id'],counts=counts))
            with store.db:
                store.db.execute('UPDATE segments SET data=? WHERE id=?',(json.dumps(seg,ensure_ascii=False),seg['id']))
        d.setdefault('pre_redaction_text',d['text'])
        d['text']='\n\n'.join(s['text'] for s in d['segments'])
        d['content_hash']=digest(d['text'])
        d.setdefault('redaction_events',[]).append(dict(created_at=now(),method='explicit_operator_spans_case_local_roles',summary=summary))
        d['modification_notice']='Whitespace/Unicode normalization and explicit case-local minimization applied; consult retained source and revision-bound review.'
        # Every prior attestation is invalidated after a transformation.
        for field in ('privacy_status','safety_status','factual_verification','editorial_status'):
            d[field]='pending'
        d['excluded_from_training']=True
        d['post_redaction_flags']=privacy_safety(d['text'])
        store.save_document(d,'minimized_pending_review')
        store.event('redact','candidate_minimized_reviews_invalidated',d['source_id'],d['id'])
    return len(plans)
