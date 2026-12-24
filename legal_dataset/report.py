"""Measured stage/coverage reports; unknown denominators stay null."""
import csv
import io
import json
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date

from .policy import VERSION, atomic, now
from .quality import validate_document
from .resources import summary as resource_summary,storage_estimate


def report(store, sources, settings):
    docs = list(store.documents())
    queues = list(store.db.execute('SELECT * FROM queue'))
    artifacts = list(store.db.execute('SELECT * FROM artifacts'))
    by_source, gaps = [], []
    for sid, source in sources.items():
        sq = [q for q in queues if q['source_id'] == sid]
        sd = [d for d in docs if d['source_id'] == sid]
        sa = [a for a in artifacts if a['source_id'] == sid]
        row = dict(source_id=sid,known_published_inventory=source.inventory_count,discovered_urls=len(sq),
                   queue_states=dict(Counter(q['state'] for q in sq)),live_acquired=len([a for a in sa if a['origin']=='live']),
                   existing_local_artifacts=len([a for a in sa if a['origin']!='live']),parsed_documents=len(sd),
                   normalized_documents=sum(bool(d.get('content_hash')) for d in sd),raw_bytes=sum(a['bytes'] for a in sa),
                   normalized_utf8_bytes=sum(len(d['text'].encode('utf-8')) for d in sd),
                   provisions=sum(s['kind']=='provision' for d in sd for s in d['segments']),
                   segments=sum(len(d['segments']) for d in sd),
                   language_counts=dict(Counter(d['language'] for d in sd)),
                   rights_status=source.rights['status'],coverage_fraction=None,coverage_status='unknown_denominator')
        by_source.append(row)
        try:
            source.require_permission()
            reason='inventory_not_verified'
        except ValueError as exc:
            reason=str(exc)
        gaps.append(dict(source_id=sid,category='permission_or_inventory',reason=reason,
                         attempted_action='public_portal_discovery_and_policy_gate',
                         next_action='Review official access/reuse terms and record scoped permission evidence; then resume the saved queue.'))
    years=[]
    for sid in sources:
        for year in range(date.fromisoformat(settings['case_start']).year,date.fromisoformat(settings['case_end']).year+1):
            yd=[d for d in docs if d['source_id']==sid and d.get('decision_date') and d['decision_date'].startswith(str(year))]
            years.append(dict(source_id=sid,year=year,date_semantics='decision_date',court=None,district=None,
                              published_inventory=None,parsed_decisions=len(yd),coverage='future_pending' if year>date.today().year else 'unknown'))
    partitions=Counter((d['document_type'],d['language'],d.get('split') or 'unassigned') for d in docs)
    partitions=[dict(document_type=k[0],language=k[1],split=k[2],documents=n) for k,n in sorted(partitions.items())]
    state=dict(schema_version=VERSION,generated_at=now(),scope='All discoverable eligible Bangladesh legal and judicial publications; inventory incomplete',
               case_start=settings['case_start'],case_end=settings['case_end'],include_older_laws=settings['include_older_laws'],
               sources=by_source,queue_total=len(queues),queue_states=dict(Counter(q['state'] for q in queues)),
               artifacts=len(artifacts),documents=len(docs),segments=sum(len(d['segments']) for d in docs),
               annotations=store.db.execute('SELECT count(*) FROM annotations').fetchone()[0],
               training_eligible=sum(not validate_document(d,sources.get(d['source_id']),store) for d in docs),
               qualified_human_reviewed=sum(d.get('factual_verification')=='approved' and bool(d.get('reviews')) for d in docs),partitions=partitions,
               token_accounting=dict(exact_tokens=None,reason='No intended model tokenizer provided; no model/tokenizer downloaded.',
                                     whitespace_units=sum(len(d['text'].split()) for d in docs),whitespace_units_are_not_tokens=True),
               completeness='not_established',readiness='blocked_pending_rights_privacy_semantics_and_inventory',
               missing_source_classes=['tribunal-specific published decisions','ministry and agency rule catalogs','cause-list/status bulk permissions','all district/court historical inventories'])
    measurements=[]
    for r in store.db.execute('SELECT stage,SUM(items) items,SUM(elapsed_seconds) seconds,COUNT(*) runs FROM measurements GROUP BY stage'):
        measurements.append(dict(stage=r['stage'],measured_items=r['items'],elapsed_seconds=r['seconds'],measurements=r['runs'],
                                 items_per_second=r['items']/r['seconds'] if r['seconds'] else None,
                                 scope='Measured local stage calls; includes repeated processing, not unique corpus throughput.'))
    state['performance']=measurements
    state['resources']=resource_summary(store.root)
    state['storage_estimate']=storage_estimate(sum(a['bytes'] for a in artifacts),len(docs),settings)
    state['log_retention']=dict(days=settings['log_retention_days'],max_events=settings['max_log_events'],
                                event_rows=store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0])
    for filename,obj in [('status.json',state),('gaps.json',gaps),('year_coverage.json',years)]:
        atomic(store.root/'reports'/filename,obj)
    out=io.StringIO()
    writer=csv.DictWriter(out,fieldnames=['source_id','year','date_semantics','court','district','published_inventory','parsed_decisions','coverage'])
    writer.writeheader();writer.writerows(years)
    atomic(store.root/'reports/coverage.csv',out.getvalue())
    atomic(store.root/'reports/effective_config.json',dict(schema_version=VERSION,settings=settings,sources=[asdict(s) for s in sources.values()]))
    atomic(store.root/'reports/DATASET_CARD.md',f'''# Bangladesh legal dataset engineering candidate

Research purpose: source-grounded general legal-language learning for a future ~4B model. No training runs are started by this system. It is not individualized legal advice and no model is a licensed lawyer or judge.

Measured local artifacts: {len(artifacts)}; parsed documents: {len(docs)}; segments: {state['segments']}. Nationwide completeness is not established. Publication selection, digitization and source-access bias remain unknown. No qualified expert review is claimed. Live collection and pre-existing local materials are counted separately in status.json.

Rights, factual accuracy, privacy, safety, source-group splits and current-law applicability are independent gates. No source has been approved here merely because it is official or publicly accessible. No unapproved material is indexed for RAG or released for training. Original and consolidated wording must remain distinct; unavailable historical versions stay unknown. Query dates require evidence-backed valid intervals. Source dates are not automatically commencement dates.

No target tokenizer is configured. Whitespace units are not model tokens. All source subsets and languages remain visible in status.json. All unreviewed source-derived analyses remain excluded. Prohibited uses include private-party profiling, criminal facilitation, operational evasion and unsupported guilt or penalty predictions. Missing sources, unknown denominators and future years appear in gaps.json and year_coverage.json.

Readiness: blocked. All production releases require version-bound qualified review and permitted training/redistribution rights. Export reports report actual eligible counts; a zero-record result is not a training dataset.
''')
    return state
