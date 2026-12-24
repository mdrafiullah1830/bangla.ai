"""Metadata-only, explicitly targeted review queue; never manufactures signoff."""
from collections import Counter

from .policy import atomic,now
from .quality import validate_all


QUALIFICATIONS={
    'legal':'Bangladesh legal research/practice expertise; inspect retained source revision and exact evidence.',
    'privacy':'Privacy/minimization expertise; inspect protected identities and linked-attribute risks.',
    'safety':'Appropriate safety expertise; inspect context and unsafe or misleading transformations.',
    'source_policy':'Review source-scoped acquisition/retention and training/redistribution evidence separately.',
}


def review_queue(store,sources):
    validation=validate_all(store,sources)
    failures={r['id']:r['rules'] for r in validation['failures']}
    items=[];components=[]
    for d in store.documents():
        reasons=sorted(failures.get(d['id'],[]))
        quality=d.get('quality_flags',[])
        # Priority is an inspectable operational heuristic, not a quality/legal score.
        priority=100*bool(d.get('critical_conflicts'))+80*bool(d.get('reidentification_review_required'))
        priority+=50*bool(d.get('document_type') in ('constitution','law','ordinance'))
        priority+=40*bool(d.get('ocr_confidence') is not None or any('ocr' in f or 'encoding' in f for f in quality))
        priority+=len(reasons)
        # No titles, source URLs, quotes, parties, private values or reviewer names.
        items.append(dict(document_id=d['id'],artifact_id=d['artifact_id'],source_id=d['source_id'],
                          revision_id=d['revision_id'],content_hash=d.get('content_hash'),
                          document_type=d['document_type'],language=d['language'],priority=priority,
                          blocking_rules=reasons,qualified_signoff_required=True,
                          eligible=d['id'] in validation['eligible_ids']))
        source=sources[d['source_id']]
        settings=getattr(store,'settings',{}).get('quality_thresholds',{})
        thresholds=settings.get(d['document_type'],settings.get('default',{}))
        components.append(dict(document_id=d['id'],source_id=d['source_id'],
                               authority_tier=source.authority_tier,rights_approved=source.export_allowed(),
                               characters=len(d['text']),segments=len(d['segments']),
                               symbol_ratio=sum(not c.isalnum() and not c.isspace() for c in d['text'])/max(1,len(d['text'])),
                               ocr_confidence=d.get('ocr_confidence'),configured_thresholds=thresholds,
                               extraction_flags=sorted(quality),review_states={f:d.get(f) for f in
                                   ('factual_verification','editorial_status','privacy_status','safety_status')},
                               review_attestation_present={f:bool(d.get('reviews',{}).get(f)) for f in
                                   ('factual_verification','editorial_status','privacy_status','safety_status')},
                               interval_verified=d.get('interval_verified') is True,
                               open_ended_verified=d.get('open_ended_verified') is True,
                               blocking_rules=reasons,eligible=d['id'] in validation['eligible_ids']))
    items.sort(key=lambda r:(-r['priority'],r['document_id']))
    result=dict(created_at=now(),selection_method='targeted_risk_prioritization_not_representative_sampling',
                priority_is_heuristic=True,qualifications=QUALIFICATIONS,documents=len(items),
                eligible=validation['eligible'],blocking_rule_counts=dict(sorted(Counter(
                    rule for item in items for rule in item['blocking_rules']).items())),
                invalid_annotation_ids=validation['invalid_annotation_ids'],items=items,
                automatic_validation_is_not_human_verification=True,approvals_created=0)
    atomic(store.root/'reports/review_queue.json',result)
    atomic(store.root/'reports/quality_components.json',dict(created_at=now(),documents=len(components),
        eligible=validation['eligible'],excluded=len(components)-validation['eligible'],components=components,
        composite_legal_accuracy_score=None,semantic_verification='not_performed',
        limitations='Measured heuristic components and recorded gates, not source completeness, legal correctness or human review certification.'))
    return result
