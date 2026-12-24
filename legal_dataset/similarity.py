"""Deterministic min-hash candidate fingerprints plus inspectable exact Jaccard scoring."""
import re
from collections import defaultdict

from .policy import digest


def fingerprints(text):
    words=set(re.findall(r'\w+',text.casefold()))
    if not words:return words,None
    signature=tuple(min(int(digest(str(seed)+':'+w)[:16],16) for w in words) for seed in range(32))
    return words,signature


def candidates(documents,threshold=.9):
    if not 0<threshold<=1:raise ValueError('invalid_similarity_threshold')
    docs={};buckets=defaultdict(list);pairs=set()
    for d in documents:
        words,signature=fingerprints(d['text']);docs[d['id']]=(d,words,signature)
        if signature is None:continue
        for band in range(8):
            key=(band,signature[band*4:band*4+4]);old=buckets[key]
            for other in old:pairs.add(tuple(sorted((other,d['id']))))
            old.append(d['id'])
    out=[]
    for a,b in sorted(pairs):
        x=docs[a][1];y=docs[b][1];score=len(x&y)/len(x|y) if x|y else 0
        if score>=threshold:out.append(dict(a=a,b=b,jaccard=score,threshold=threshold,action='review_only',merged=False,
                                            fingerprint='32-minhash-8-bands-v1'))
    return out


def overlap_audit(docs,threshold=.9):
    docs=list(docs);by_id={d['id']:d for d in docs};near=candidates(docs,threshold)
    near_cross=[p for p in near if by_id[p['a']].get('split') and by_id[p['b']].get('split') and
                by_id[p['a']]['split']!=by_id[p['b']]['split']]
    citations=defaultdict(set);quotes=defaultdict(set)
    for d in docs:
        if not d.get('split'):continue
        for c in d.get('citation_candidates',[]):citations[c['citation_text']].add(d['split'])
        for line in d['text'].splitlines():
            if len(line)>100:quotes[digest(line)].add(d['split'])
    return dict(near_duplicate_cross_split=near_cross,shared_citation_strings=sum(len(s)>1 for s in citations.values()),
                shared_long_line_hashes=sum(len(s)>1 for s in quotes.values()),threshold=threshold,
                limitations='Candidate recall is heuristic; shared statutes/citations do not by themselves establish leakage.')


def calibration(labeled_pairs,threshold=.9):
    if not labeled_pairs:return dict(status='not_calibrated',items=0,threshold=threshold)
    tp=fp=fn=tn=0
    for p in labeled_pairs:
        if set(p)!={'a','b','duplicate'} or type(p['duplicate']) is not bool:raise ValueError('invalid_similarity_calibration_pair')
        a,_=fingerprints(p['a']);b,_=fingerprints(p['b']);score=len(a&b)/len(a|b) if a|b else 0
        predicted=score>=threshold
        tp+=predicted and p['duplicate'];fp+=predicted and not p['duplicate']
        fn+=not predicted and p['duplicate'];tn+=not predicted and not p['duplicate']
    return dict(status='measured_on_supplied_labels',items=len(labeled_pairs),threshold=threshold,true_positive=tp,false_positive=fp,
                false_negative=fn,true_negative=tn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,
                production_calibration='Requires representative qualified-reviewed pairs; synthetic fixtures are insufficient.')
