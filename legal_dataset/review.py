"""Import explicit human attestations; no command manufactures a reviewer."""
from datetime import date

from .policy import VERSION

REVIEW_FIELDS = {'factual_verification', 'editorial_status', 'privacy_status', 'safety_status'}
METADATA = {'canonical_legal_id', 'official_identifier', 'document_type', 'edition', 'legal_status', 'court_id', 'case_id', 'decision_id',
            'publication_date', 'decision_date', 'commencement_date', 'repeal_date', 'valid_from', 'valid_to', 'interval_verified',
            'open_ended_verified', 'split_group', 'case_family_id', 'duplicate_group', 'grouping_review', 'critical_conflicts',
            'reidentification_review_required','resolved_quality_flags'}


def apply_reviews(store, reviews):
    if not isinstance(reviews, list):
        raise ValueError('review_file_must_be_array')
    docs = {d['id']: d for d in store.documents()}
    changes = []
    for review in reviews:
        required = {'document_id', 'revision_id', 'content_hash', 'reviewer_id', 'reviewer_category', 'reviewed_at', 'outcome', 'evidence', 'fields', 'metadata'}
        if not required.issubset(review) or set(review)-required-{'corpus_view_hash'} or review['document_id'] not in docs:
            raise ValueError('invalid_review_schema')
        d = docs[review['document_id']]
        if review['revision_id'] != d['revision_id']:
            raise ValueError('review_revision_mismatch')
        if not d.get('content_hash') or review['content_hash'] != d['content_hash']:
            raise ValueError('review_transformation_hash_mismatch')
        from .structure import corpus_view_hash
        if any(s.get('corpus_text',s['text'])!=s['text'] for s in d['segments']):
            if review.get('corpus_view_hash')!=corpus_view_hash(d):raise ValueError('review_corpus_view_hash_required')
        if review['reviewer_category'] not in ('qualified_legal', 'qualified_privacy', 'qualified_safety'):
            raise ValueError('qualified_human_review_required')
        if not review['reviewer_id'] or not review['evidence'] or not review['fields']:
            raise ValueError('reviewer_and_evidence_required')
        reviewed = date.fromisoformat(review['reviewed_at'])
        if reviewed > date.today():
            raise ValueError('future_review_invalid')
        if review['outcome'] not in ('accept', 'correct', 'reject', 'unresolved'):
            raise ValueError('invalid_review_outcome')
        if not isinstance(review['metadata'], dict) or set(review['metadata']) - METADATA:
            raise ValueError('invalid_review_metadata')
        legal_metadata=set(review['metadata'])-{'reidentification_review_required'}
        if legal_metadata and review['reviewer_category'] != 'qualified_legal':
            raise ValueError('legal_metadata_requires_qualified_legal_review')
        if legal_metadata and not any(f in ('factual_verification', 'editorial_status') for f in review['fields']):
            raise ValueError('metadata_requires_legal_review_field')
        if 'reidentification_review_required' in review['metadata']:
            if (type(review['metadata']['reidentification_review_required']) is not bool or
                    review['reviewer_category'] not in ('qualified_privacy','qualified_legal') or 'privacy_status' not in review['fields']):
                raise ValueError('privacy_risk_resolution_requires_qualified_review')
        resolved=review['metadata'].get('resolved_quality_flags',[])
        reviewable={'generic_template_requires_review','pdf_layout_requires_review','rotated_page_requires_review','ambiguous_table_structure','template_drift_requires_adapter_review'}
        if not isinstance(resolved,list) or any(flag not in reviewable for flag in resolved):
            raise ValueError('quality_flag_requires_actual_remediation_or_environment_change')
        for field in review['fields']:
            if field not in REVIEW_FIELDS:
                raise ValueError('unknown_review_field')
            if field in ('factual_verification', 'editorial_status') and review['reviewer_category'] != 'qualified_legal':
                raise ValueError('legal_review_qualification_required')
        changes.append((d, review))
    for d, review in changes:
        # Preserve prior attestations; user-provided review is never relabeled as an AI verification.
        d.setdefault('review_history', []).append(review)
        d.setdefault('reviews', {})
        for field in review['fields']:
            d['reviews'][field] = {k: v for k, v in review.items() if k not in ('fields', 'metadata', 'document_id')}
            d['reviews'][field]['schema_version'] = VERSION
            d[field] = 'approved' if review['outcome'] == 'accept' else 'pending' if review['outcome'] in ('correct', 'unresolved') else 'rejected'
        d.update({k:v for k,v in review['metadata'].items() if k!='resolved_quality_flags'})
        if review['outcome']=='accept':d['quality_flags']=[flag for flag in d['quality_flags'] if flag not in review['metadata'].get('resolved_quality_flags',[])]
        # Rights and heldout gates still apply at validation/export.
        d['excluded_from_training'] = not all(d[f] == 'approved' for f in REVIEW_FIELDS)
        store.save_document(d, 'human_review_recorded')
        store.event('review', 'revision_bound_attestation_imported', d['source_id'], d['id'])
    return len(changes)
