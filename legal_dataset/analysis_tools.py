"""Reviewed aliases, temporal terminology, annotation agreement and privacy-risk screening."""
import json
import re
from collections import Counter,defaultdict
from datetime import date

from .legal import temporal_lookup
from .policy import atomic,digest,stable_id


def validate_aliases(aliases,documents):
    from .legal import skeleton,validate_entity
    if not isinstance(aliases,list):raise ValueError('alias_array_required')
    for a in aliases:
        fields={'alias','law_id','jurisdiction','status','reviewer_category','confidence','evidence','valid_from','valid_to','reviewed_at','reviewer_id'}
        if set(a)!=fields or not a['alias'] or not a['law_id'] or not a['reviewer_id']:raise ValueError('invalid_alias_schema')
        if a['status']!='approved' or a['reviewer_category']!='qualified_legal' or a['confidence']!='high':raise ValueError('alias_review_required')
        if date.fromisoformat(a['reviewed_at'])>date.today():raise ValueError('future_alias_review')
        if not a['valid_from'] or not a['valid_to'] or date.fromisoformat(a['valid_from'])>=date.fromisoformat(a['valid_to']):raise ValueError('alias_valid_interval_required')
        e=skeleton('citation');e['evidence']=a['evidence'];validate_entity(e,documents)
    return aliases


def resolve_citations(doc,entities,aliases,as_of):
    if as_of:date.fromisoformat(as_of)
    approved=[e for e in entities if e.get('review_status')=='accept' and e.get('reviewer_category')=='qualified_legal']
    resolved=[]
    for c in doc.get('citation_candidates',[]):
        out=dict(c);out['target_id']=None;out['resolution_status']='unresolved'
        match=re.search(r'(?:sections?|articles?|ধারা|অনুচ্ছেদ)\s*([০-৯0-9]+[ক-হA-Za-z]?(?:\([০-৯0-9ক-হA-Za-z]+\))*)',c['citation_text'],re.I)
        label=match[1].translate(str.maketrans('০১২৩৪৫৬৭৮৯','0123456789')) if match else None
        seg=next((s for s in doc.get('segments',[]) if s.get('id')==c.get('segment_id')),None)
        prefix=seg['text'][max(0,c.get('start',0)-80):c.get('start',0)] if seg else ''
        suffix=seg['text'][c.get('end',0):c.get('end',0)+50] if seg else ''
        internal=(c.get('scope')=='internal' or bool(re.search(r'(?i)এই\s+(?:আইনের|সংবিধানের)\s*$',prefix)) or
                  bool(re.match(r'(?i)\s+of\s+this\s+(?:act|law|constitution)\b',suffix)))
        law=doc.get('canonical_legal_id') if internal else None
        matching_aliases=[a for a in aliases if a.get('status')=='approved' and a.get('reviewer_category')=='qualified_legal' and
                          a.get('evidence') and a.get('confidence')=='high' and
                          (a.get('alias')==c['citation_text'] or re.search(re.escape(a.get('alias',''))+r'\s*$',prefix)) and
                          a.get('jurisdiction')==doc['jurisdiction'] and as_of and a.get('valid_from') and a.get('valid_to') and a['valid_from']<=as_of<a['valid_to']]
        alias_targets={a.get('law_id') for a in matching_aliases}
        if len(alias_targets)==1:law=next(iter(alias_targets))
        if len(alias_targets)>1:
            out['resolution_status']='ambiguous_alias';resolved.append(out);continue
        versions=[e for e in approved if e.get('entity_type')=='provision' and e.get('law_id')==law and
                  e.get('number','').translate(str.maketrans('০১২৩৪৫৬৭৮৯','0123456789'))==label] if law and label else []
        targets=[]
        if as_of:
            for pid in sorted({e['provision_id'] for e in versions}):
                lookup=temporal_lookup(versions,as_of,doc['jurisdiction'],pid)
                if lookup['status']=='found':targets.extend(lookup['matches'])
        if len(targets)==1:
            out.update(target_id=targets[0]['provision_id'],resolution_status='resolved_reviewed_registry',
                       applicability_verified=True,resolution_date=as_of,target_evidence=targets[0]['evidence'])
        elif len(targets)>1:out['resolution_status']='ambiguous_versions'
        resolved.append(out)
    return resolved


def glossary(entities,term,law_id,as_of):
    date.fromisoformat(as_of)
    matches=[];uncertain=[]
    for e in entities:
        if (e.get('entity_type')!='term' or e.get('term')!=term or e.get('law_id')!=law_id or
                e.get('review_status')!='accept' or e.get('reviewer_category')!='qualified_legal'):continue
        if not e.get('valid_from') or not e.get('valid_to') or not e.get('evidence'):
            uncertain.append(e);continue
        date.fromisoformat(e['valid_from']);date.fromisoformat(e['valid_to'])
        if e['valid_from']<=as_of<e['valid_to']:matches.append(e)
    status='ambiguous' if len(matches)>1 else 'insufficient_evidence' if uncertain else 'found' if matches else 'not_found'
    return dict(status=status,term=term,law_id=law_id,as_of=as_of,matches=matches,uncertain_versions=uncertain)


def agreement(first,second,threshold=.95,minimum_items=20):
    if not 0<threshold<=1 or minimum_items<1:raise ValueError('invalid_gold_threshold')
    def index(rows):
        result={}
        for row in rows:
            if set(row)!={'id','reviewer_id','reviewer_category','labels'} or row['reviewer_category']!='qualified_legal':
                raise ValueError('qualified_independent_annotation_required')
            if row['id'] in result:raise ValueError('duplicate_annotation_id')
            result[row['id']]=row
        return result
    a=index(first);b=index(second)
    if set(a)!=set(b):raise ValueError('double_annotation_coverage_mismatch')
    if any(a[k]['reviewer_id']==b[k]['reviewer_id'] for k in a):raise ValueError('independent_reviewers_required')
    fields=sorted({f for r in first+second for f in r['labels']});metrics={};disagreements=[]
    for field in fields:
        pairs=[(a[k]['labels'].get(field),b[k]['labels'].get(field)) for k in sorted(a)]
        left=Counter(json.dumps(x,sort_keys=True) for x,y in pairs);right=Counter(json.dumps(y,sort_keys=True) for x,y in pairs)
        n=len(pairs);same=sum(x==y for x,y in pairs);observed=same/n if n else None
        expected=sum(left[x]*right[x] for x in set(left)|set(right))/(n*n) if n else None
        kappa=(observed-expected)/(1-expected) if n and expected!=1 else None
        metrics[field]=dict(items=n,exact_agreement=observed,cohens_kappa=kappa)
        disagreements.extend(dict(id=k,field=field) for k in sorted(a) if a[k]['labels'].get(field)!=b[k]['labels'].get(field))
    return dict(items=len(a),threshold=threshold,minimum_items=minimum_items,fields=metrics,disagreements=disagreements,
                gold_ready=bool(fields) and len(a)>=minimum_items and all(m['exact_agreement']>=threshold for m in metrics.values()),
                adjudication_required=bool(disagreements),qualifications='Attested by imported reviewer records; not independently certified by software.')


def risk_screen(records,minimum_group=5):
    """Explicit quasi-identifier combinations only; a heuristic flag is not anonymity certification."""
    if not 2<=minimum_group<=100:raise ValueError('invalid_privacy_group_threshold')
    buckets=defaultdict(list)
    allowed={'district','age_band','occupation_category','event_year','case_category'}
    for r in records:
        if set(r)!={'id','quasi_identifiers'} or set(r['quasi_identifiers'])-allowed:raise ValueError('invalid_quasi_identifier_schema')
        attrs=r['quasi_identifiers']
        if any(not isinstance(v,(str,int)) or isinstance(v,bool) for v in attrs.values()):raise ValueError('invalid_quasi_identifier_value')
        signature=digest(json.dumps(attrs,ensure_ascii=False,sort_keys=True))
        buckets[signature].append(r['id'])
    return dict(threshold=minimum_group,records=len(records),risky_ids=sorted(i for ids in buckets.values() if len(ids)<minimum_group for i in ids),
                review_required=True,certifies_anonymity=False)
