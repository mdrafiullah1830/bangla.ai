"""Detect explicit structured inconsistencies without deciding which source is correct."""
import json
from collections import defaultdict

from .legal import ENTITY_ID_FIELDS
from .policy import atomic, stable_id


def detect(entities,documents):
    by_id=defaultdict(list);conflicts=[]
    for e in entities:
        kind=e.get('entity_type')
        if kind in ENTITY_ID_FIELDS and e.get(ENTITY_ID_FIELDS[kind]):
            by_id[(kind,e[ENTITY_ID_FIELDS[kind]])].append(e)
    def add(kind,keys,records,critical=True):
        refs=[dict(document_id=v['document_id'],segment_id=v['segment_id'],start=v['start'],end=v['end']) for e in records for v in e.get('evidence',[])]
        c=dict(id=stable_id('conflict',kind,keys,refs),conflict_type=kind,entity_ids=keys,evidence_references=refs,
               critical=critical,resolution_status='open',resolution=None)
        if c not in conflicts:conflicts.append(c)
    for (kind,key),group in by_id.items():
        fields={'law':['official_number','title_original','commencement_date','legal_status'],
                'decision':['decision_date','case_id','court_id'],
                'claim':['claim_type','text','speaker_role']}.get(kind,[])
        for field in fields:
            if len({str(e[field]) for e in group if e.get(field) is not None})>1:
                add('conflicting_'+field,[key],group)
        for e in group:
            if kind=='law' and e.get('commencement_date') and e.get('publication_date'):
                # Retroactivity may be lawful: differing dates are not inherently a legal contradiction.
                pass
            if e.get('valid_from') and e.get('valid_to') and e['valid_from']>=e['valid_to']:
                add('invalid_valid_interval',[key],[e])
    for d in documents:
        if d.get('commencement_date') and d.get('repeal_date') and d['commencement_date']>d['repeal_date']:
            add('commencement_after_repeal',[d['id']],[],True)
            conflicts[-1]['document_ids']=[d['id']]
    # Different text in editions is a comparison task, not a verified amendment or mistranslation.
    provisions=defaultdict(list)
    for e in entities:
        if e.get('entity_type')=='provision' and e.get('law_id') and e.get('number'):
            provisions[(e['law_id'],e['number'])].append(e)
    for key,group in provisions.items():
        for i,a in enumerate(group):
            for b in group[i+1:]:
                if a.get('text') and b.get('text') and a['text']!=b['text']:
                    add('edition_text_difference_requires_review',[a.get('provision_id'),b.get('provision_id')],[a,b],
                        critical=a.get('language')==b.get('language') and a.get('revision_id')==b.get('revision_id'))
    return conflicts


def run(store):
    entities=[json.loads(r[0]) for r in store.db.execute('SELECT data FROM annotations')]
    docs=list(store.documents())
    conflicts=detect(entities,docs)
    for d in docs:
        ids={c['id'] for c in conflicts if c['critical'] and
             (d['id'] in c.get('document_ids',[]) or any(e['document_id']==d['id'] for e in c['evidence_references']))}
        if ids:
            d['critical_conflicts']=sorted(set(d.get('critical_conflicts',[]))|ids)
            d['excluded_from_training']=True
            store.save_document(d,'conflict_review_required')
    atomic(store.root/'reports/conflicts.json',conflicts)
    return dict(conflicts=len(conflicts),critical=sum(c['critical'] for c in conflicts),resolved_automatically=0)
