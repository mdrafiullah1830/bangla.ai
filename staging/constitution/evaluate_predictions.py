#!/usr/bin/env python3
"""Mechanical quotation/citation diagnostics on user-supplied model predictions.

Not a semantic correctness judge. Does not load models, train or call a network.
Prediction JSONL: {id, model_id, model_revision, answer,
                  citations:[{document_id, quote}]}
"""
import argparse,json,re,unicodedata
from pathlib import Path
HERE=Path(__file__).resolve().parent
def normal(s):return re.sub(r'\s+',' ',unicodedata.normalize('NFC',s)).strip()
def evaluate(probes,predictions):
    expected={p['id']:p for p in probes};seen=set();results=[];identities=set()
    for p in predictions:
        pid=p['id']
        if pid not in expected or pid in seen:raise ValueError('Unknown or duplicate prediction id: '+pid)
        seen.add(pid);case=expected[pid]
        if not p.get('model_id') or not p.get('model_revision'):raise ValueError('Model identity/revision required')
        identities.add((p['model_id'],p['model_revision']))
        ans=p['answer'];cites=p.get('citations',[])
        valid=bool(cites) and all(c.get('document_id')==case['document_id'] and bool(c.get('quote','').strip()) and normal(c['quote']) in normal(case['context']) and normal(c['quote']) in normal(ans) for c in cites)
        missing=[f for f in case['required_source_fragments'] if normal(f) not in normal(ans)]
        results.append(dict(id=pid,citations_grounded_in_expected_context=valid,required_quote_fragments_present=not missing,missing_fragments=missing,semantic_review='pending_human_review'))
    if len(identities)>1:raise ValueError('Use a separate run for each model/revision')
    return dict(purpose='seen-source quotation diagnostics; not heldout generalization or semantic accuracy',model_identity_as_reported=list(identities),probes_total=len(probes),predictions_supplied=len(predictions),missing_prediction_ids=sorted(set(expected)-seen),citation_checks_passed=sum(r['citations_grounded_in_expected_context'] for r in results),fragment_checks_passed=sum(r['required_quote_fragments_present'] for r in results),results=results,semantic_correctness='not_scored',training_or_improvement_claim=False)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('predictions',type=Path);parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    probes=[json.loads(l) for l in (HERE/'diagnostic_probes.jsonl').read_text().splitlines()]
    preds=[json.loads(l) for l in args.predictions.read_text().splitlines()]
    report=evaluate(probes,preds)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print('Wrote mechanical report; semantic review remains pending.')
if __name__=='__main__':main()
