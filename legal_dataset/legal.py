"""Evidence-bound legal structures; patterns propose links and never decide law."""
import json
import re
from datetime import date
from difflib import SequenceMatcher

from .policy import VERSION, digest, stable_id

DOMAINS = ['constitutional', 'civil', 'criminal', 'administrative', 'commerce', 'labour', 'family', 'property', 'regulatory', 'procedural', 'other', 'unknown']
CLAIM_TYPES = ['allegation', 'denial', 'submission', 'admitted_fact', 'disputed_fact', 'judicial_finding', 'rejected_assertion',
               'evidence_discussion', 'framed_issue', 'reasoning', 'holding', 'observation', 'disposition', 'remedy',
               'statutory_rule', 'sanction', 'procedure', 'definition', 'quotation', 'unknown']
ENTITY_FIELDS = {
    'law': ['law_id', 'title_original', 'title_alternate', 'instrument_type', 'official_number', 'enactment_year', 'authority', 'jurisdiction', 'publication_date', 'enactment_date', 'commencement_date', 'legal_status', 'language', 'edition', 'parent_law_id', 'enabling_authority_id', 'schedule_ids', 'manifestation_ids'],
    'provision': ['provision_id', 'law_id', 'number', 'parent_provision_id', 'hierarchy', 'heading', 'text', 'segment_id', 'exception_ids', 'schedule_ids', 'revision_id', 'valid_from', 'valid_to', 'interval_verified', 'open_ended_verified', 'amendment_event_ids', 'language', 'edition', 'jurisdiction'],
    'amendment': ['event_id', 'event_type', 'amending_law_id', 'target_law_id', 'target_provision_id', 'original_label', 'new_label', 'publication_date', 'effective_date', 'transition_text', 'savings_text', 'resolution_status'],
    'case': ['case_id', 'court_id', 'official_reference', 'case_type', 'filing_year', 'jurisdiction', 'district', 'procedural_posture', 'case_family_id', 'joined_case_ids'],
    'decision': ['decision_id', 'case_id', 'court_id', 'decision_date', 'publication_date', 'citation', 'decision_type', 'procedural_posture', 'paragraph_ids', 'reasoning_claim_ids', 'disposition_claim_ids', 'provision_ids', 'precedent_ids', 'opinion_structure', 'publication_limitations', 'completeness'],
    'timeline': ['event_id', 'case_id', 'decision_id', 'event_type', 'event_date', 'date_precision', 'actor_role', 'scheduled_or_completed', 'jurisdiction'],
    'claim': ['claim_id', 'decision_id', 'claim_type', 'speaker_role', 'court_id', 'procedural_stage', 'text', 'certainty', 'issue_ids', 'reasoning_ids', 'disposition_ids', 'evidence_claim_ids', 'provision_ids', 'review_outcome'],
    'citation': ['citation_id', 'citation_text', 'source_document_id', 'segment_id', 'span_start', 'span_end', 'target_id', 'relation_type', 'applicable_date', 'resolution_status'],
    'relationship': ['relationship_id', 'from_id', 'to_id', 'relationship_type', 'effective_date', 'resolution_status', 'reviewer_rationale'],
    'term': ['term_id', 'term', 'normalized_term', 'language', 'law_id', 'provision_id', 'definition_kind', 'definition', 'context', 'equivalent_term_id', 'valid_from', 'valid_to'],
    'court': ['court_id', 'name_bn', 'name_en', 'court_type', 'jurisdiction', 'district', 'parent_court_id', 'historical_aliases', 'valid_from', 'valid_to'],
    'sanction': ['sanction_id', 'provision_id', 'decision_id', 'kind', 'minimum', 'maximum', 'alternatives', 'currency', 'conditions', 'exceptions', 'statutory_or_imposed', 'valid_from', 'valid_to'],
    'statistic': ['statistic_id', 'metric', 'value', 'unit', 'reporting_start', 'reporting_end', 'court_id', 'geographic_scope', 'definitions', 'caveats', 'revision_id'],
    'qa': ['qa_id', 'question', 'answer', 'answer_kind', 'grounding_document_ids', 'segment_ids', 'scenario_type', 'synthetic', 'generator_provider', 'generator_model', 'generator_version', 'split_group', 'split'],
    'conflict': ['conflict_id', 'claim_ids', 'conflict_type', 'critical', 'resolution_status', 'reviewer_rationale', 'resolution_evidence_ids'],
}
ENTITY_ID_FIELDS = {'law':'law_id','provision':'provision_id','amendment':'event_id','case':'case_id','decision':'decision_id',
                    'timeline':'event_id','claim':'claim_id','citation':'citation_id','relationship':'relationship_id','term':'term_id',
                    'court':'court_id','sanction':'sanction_id','statistic':'statistic_id','qa':'qa_id','conflict':'conflict_id'}


def identity(entity_type, authority, official_id, discriminator=None):
    if not authority or not official_id:
        return None
    # Court + reference + decision discriminator avoid collisions across courts and decisions.
    return stable_id(entity_type, authority, official_id, discriminator)


def skeleton(entity_type):
    if entity_type not in ENTITY_FIELDS:
        raise ValueError('unknown_entity_type')
    return dict(schema_version=VERSION, entity_type=entity_type, **{k: None for k in ENTITY_FIELDS[entity_type]},
                evidence=[], provenance_class='source_extracted', confidence='unknown', reviewer_category='automated',
                review_status='pending', excluded_from_training=True)


def validate_entity(entity, documents):
    kind = entity.get('entity_type')
    if kind not in ENTITY_FIELDS or entity.get('schema_version') != VERSION:
        raise ValueError('invalid_entity_schema')
    from .schema import valid
    if not valid(kind, entity):
        raise ValueError('entity_json_schema_failed')
    expected = set(skeleton(kind))
    if set(entity) != expected:
        raise ValueError('missing_or_extra_entity_fields')
    if entity['review_status'] not in ('pending', 'accept', 'correct', 'reject', 'unresolved'):
        raise ValueError('invalid_review_status')
    if entity['confidence'] not in ('unknown', 'low', 'medium', 'high') or entity['excluded_from_training'] is not True:
        raise ValueError('invalid_entity_review_gate')
    if entity['provenance_class'] not in ('source_extracted', 'derived_summary', 'synthetic'):
        raise ValueError('invalid_provenance_class')
    if not entity['evidence']:
        raise ValueError('evidence_required')
    for ev in entity['evidence']:
        if set(ev) != {'document_id', 'segment_id', 'text', 'start', 'end'}:
            raise ValueError('invalid_evidence_schema')
        doc = documents.get(ev['document_id'])
        seg = next((s for s in doc['segments'] if s['id'] == ev['segment_id']), None) if doc else None
        if (not seg or type(ev['start']) is not int or type(ev['end']) is not int or
                not 0 <= ev['start'] < ev['end'] <= len(seg['text']) or seg['text'][ev['start']:ev['end']] != ev['text']):
            raise ValueError('evidence_span_mismatch')
    for key, val in entity.items():
        if key.endswith('_date') and val is not None:
            date.fromisoformat(val)
    if entity.get('valid_from') and entity.get('valid_to') and entity['valid_from'] >= entity['valid_to']:
        raise ValueError('invalid_valid_interval')
    if kind == 'claim':
        if entity['claim_type'] not in CLAIM_TYPES:
            raise ValueError('invalid_claim_type')
        if entity['claim_type'] in ('judicial_finding', 'holding') and entity['reviewer_category'] != 'qualified_legal':
            raise ValueError('expert_review_required_for_finding_or_holding')
        if entity['claim_type'] in ('allegation', 'denial', 'submission') and not entity['speaker_role']:
            raise ValueError('speaker_attribution_required')
    return True


def graph_errors(entities,documents):
    """Check explicit links only. Unknown references are retained as unresolved, not invented."""
    errors=[];index={}
    for e in entities:
        kind=e.get('entity_type')
        if kind not in ENTITY_ID_FIELDS:
            continue
        key=e.get(ENTITY_ID_FIELDS[kind])
        if key:
            if key in index and index[key]!=e:
                errors.append(dict(id=key,rule='duplicate_entity_identity'))
            index[key]=e
        elif e.get('review_status') in ('accept','correct'):
            errors.append(dict(id=None,rule='reviewed_entity_identity_missing'))
    docids=set(documents);segids={s['id'] for d in documents.values() for s in d['segments']}
    known=set(index)|docids|segids
    mandatory={'law':['title_original','instrument_type','authority','jurisdiction'],
               'provision':['law_id','number','segment_id'], 'case':['court_id','official_reference'],
               'decision':['case_id','court_id'], 'amendment':['amending_law_id','target_law_id','event_type'],
               'claim':['claim_type','text'], 'citation':['source_document_id','segment_id','citation_text'],
               'timeline':['case_id','event_type','date_precision'], 'relationship':['from_id','to_id','relationship_type'],
               'term':['term','law_id','provision_id','definition'], 'sanction':['kind','statutory_or_imposed'],
               'qa':['question','answer','grounding_document_ids','segment_ids'],
               'statistic':['metric','value','unit','geographic_scope'], 'conflict':['claim_ids','resolution_status']}
    target_types={'law_id':'law','parent_law_id':'law','amending_law_id':'law','target_law_id':'law','court_id':'court',
                  'parent_court_id':'court','case_id':'case','decision_id':'decision','provision_id':'provision',
                  'parent_provision_id':'provision','target_provision_id':'provision',
                  'provision_ids':'provision','joined_case_ids':'case','precedent_ids':'decision',
                  'reasoning_claim_ids':'claim','disposition_claim_ids':'claim','evidence_claim_ids':'claim',
                  'claim_ids':'claim','equivalent_term_id':'term','amendment_event_ids':'amendment'}
    for key,e in index.items():
        if e.get('review_status') in ('accept','correct'):
            for field in mandatory.get(e['entity_type'],[]):
                if e.get(field) is None or e.get(field)==[] or e.get(field)=='':
                    errors.append(dict(id=key,rule='mandatory_entity_field_missing',field=field))
        for field,val in e.items():
            if field==ENTITY_ID_FIELDS[e['entity_type']] or val is None or field in ('revision_id','generator_provider','generator_model','generator_version'):
                continue
            if field.endswith('_id') or field.endswith('_ids'):
                values=val if isinstance(val,list) else [val]
                for ref in values:
                    if not isinstance(ref,str):
                        errors.append(dict(id=key,rule='invalid_reference_value',field=field))
                    elif ref not in known:
                        errors.append(dict(id=key,rule='unresolved_reference',field=field))
                    elif field in target_types and (ref not in index or index[ref]['entity_type']!=target_types[field]):
                        errors.append(dict(id=key,rule='wrong_reference_type',field=field))
                    elif field in ('segment_id','segment_ids','paragraph_ids') and ref not in segids:
                        errors.append(dict(id=key,rule='segment_reference_not_segment',field=field))
                    elif field in ('source_document_id','grounding_document_ids') and ref not in docids:
                        errors.append(dict(id=key,rule='grounding_reference_not_document',field=field))
        if e['entity_type']=='provision' and e.get('law_id') in index and index[e['law_id']]['entity_type']!='law':
            errors.append(dict(id=key,rule='provision_parent_not_law'))
        if e['entity_type']=='decision' and e.get('case_id') in index and index[e['case_id']]['entity_type']!='case':
            errors.append(dict(id=key,rule='decision_parent_not_case'))
    # Provision and court parent hierarchies cannot cycle.
    for parent_field in ('parent_provision_id','parent_court_id'):
        for key in index:
            seen=set();cur=key
            while cur in index and index[cur].get(parent_field):
                if cur in seen:
                    errors.append(dict(id=key,rule='entity_parent_cycle'));break
                seen.add(cur);cur=index[cur][parent_field]
    return errors


def citation_candidates(doc):
    out = []
    pattern = re.compile(r'(?:[Ss]ections?|[Aa]rticles?|ধারা|অনুচ্ছেদ)\s*[০-৯0-9]+[A-Za-zক-হ]?(?:\s*\([০-৯0-9ক-হA-Za-z]+\))*|[০-৯0-9]+\s+SCOB\s*\[?[০-৯0-9]{4}\]?\s*(?:AD|HCD)\s*[০-৯0-9]+')
    for seg in doc['segments']:
        for m in pattern.finditer(seg['text']):
            out.append(dict(citation_text=m.group(), document_id=doc['id'], segment_id=seg['id'],
                            start=m.start(), end=m.end(), target_id=None, resolution_status='unresolved',
                            relation_type='explicit_reference_candidate', applicability_verified=False))
    return out


def run_link(store, source_id=None):
    count = 0
    for doc in store.documents(source_id):
        doc['citation_candidates'] = citation_candidates(doc)
        doc['legal_domains'] = ['unknown']
        doc['domain_assignment_method'] = 'no_default_inference'
        store.save_document(doc, 'linked')
        count += len(doc['citation_candidates'])
    return count


def run_annotate(store, source_id=None, entities=None):
    docs = {d['id']: d for d in store.documents(source_id)}
    if entities is not None:
        for e in entities:
            validate_entity(e, docs)
        with store.db:
            for e in entities:
                did = e['evidence'][0]['document_id']
                aid = stable_id('annotation', json.dumps(e, ensure_ascii=False, sort_keys=True))
                store.db.execute('INSERT OR IGNORE INTO annotations VALUES(?,?,?)', (aid, did, json.dumps(e, ensure_ascii=False)))
        return len(entities)
    # Prepare an explicit abstaining record; never infer facts, guilt, legal status or an outcome.
    for doc in docs.values():
        analysis = dict(schema_version=VERSION, document_id=doc['id'], allegations=None, denials=None, findings=None,
                        evidence=None, issues=None, arguments=None, reasoning=None, disposition=None, remedies=None,
                        procedure=None, offences=None, sanctions=None, appeal_status='unknown',
                        abstention_reason='requires_source_backed_annotation_and_qualified_review',
                        generation_method='deterministic_null_scaffold', reviewer_type='automated',
                        factual_verification='pending', excluded_from_training=True)
        aid = stable_id('scaffold', doc['id'], VERSION)
        with store.db:
            store.db.execute('INSERT OR IGNORE INTO annotations VALUES(?,?,?)', (aid, doc['id'], json.dumps(analysis, ensure_ascii=False)))
    return len(docs)


def temporal_lookup(versions, as_of, jurisdiction, provision_id):
    day = date.fromisoformat(as_of)
    found, uncertain = [], []
    for v in versions:
        if v.get('jurisdiction') != jurisdiction or v.get('provision_id') != provision_id:
            continue
        if not v.get('interval_verified') or not v.get('valid_from') or not v.get('evidence'):
            uncertain.append(v)
            continue
        start = date.fromisoformat(v['valid_from'])
        end = date.fromisoformat(v['valid_to']) if v.get('valid_to') else None
        if end and end <= start:
            uncertain.append(v)
            continue
        if end is None and v.get('open_ended_verified') is not True:
            uncertain.append(v)
            continue
        if start <= day and (end is None or day < end):
            found.append(v)
    state = 'ambiguous' if len(found) > 1 else 'insufficient_evidence' if uncertain else 'found' if found else 'not_found'
    return dict(status=state, as_of=as_of, jurisdiction=jurisdiction, matches=found, uncertain_versions=uncertain)


def compare_versions(old, new):
    # A textual difference is not a verified amendment event.
    return dict(opcodes=SequenceMatcher(None, old, new, autojunk=False).get_opcodes(), legal_effect='unverified', amendment_event_id=None)


def near_duplicates(docs, threshold=.9):
    from .similarity import candidates
    return candidates(docs,threshold)
