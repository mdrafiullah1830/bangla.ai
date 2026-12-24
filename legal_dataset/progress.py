"""Requirement-level evidence audit. Incomplete obligations never pass the project gate."""
import json
from collections import Counter,defaultdict
from pathlib import Path

from .policy import ROOT,atomic,contained,digest,now

BASE=ROOT/'staging/legal_dataset'
STATES={'locally_verified','implemented_not_live_verified','blocked_external_review','pending_implementation'}


def audit_requirements():
    rows=json.loads((BASE/'requirements.json').read_text())
    updates=json.loads((BASE/'requirement_evidence.json').read_text())
    if len(rows)!=900 or len({r['id'] for r in rows})!=900:
        raise ValueError('requirement_coverage_mismatch')
    known={r['id'] for r in rows}
    if set(updates)-known:
        raise ValueError('unknown_requirement_evidence_id')
    by_package=defaultdict(Counter)
    for row in rows:
        update=updates.get(row['id'])
        if not update or update['status'] not in STATES or not update.get('next_action'):
            raise ValueError('missing_requirement_disposition')
        evidence=[]
        for name in update.get('evidence',[]):
            p=contained(ROOT,name)
            if not p.is_file():
                raise ValueError('requirement_evidence_missing')
            evidence.append(dict(path=name,sha256=digest(p.read_bytes())))
        if update['status']=='locally_verified' and (not evidence or not update.get('validation')):
            raise ValueError('verified_requirement_needs_actual_evidence')
        row.update(update)
        row['evidence']=evidence
        row['updated_at']=now()
        by_package[row['work_package']][row['status']]+=1
    counts=dict(Counter(r['status'] for r in rows))
    result=dict(updated_at=now(),requirements=len(rows),work_packages=len(by_package),counts=counts,
                all_requirements_complete=counts.get('locally_verified',0)==900,
                nationwide_collection_complete=False,expert_review_complete=False,training_ready=False,
                meaning='Locally verified is scoped acceptance evidence; schemas and fixtures are not real-world legal or portal verification.')
    atomic(BASE/'requirements.json',rows)
    atomic(BASE/'requirement_summary.json',result)
    text='# Requirement acceptance audit\n\n900 requirements across 100 work packages. This is not a completion certificate. Every original requirement/acceptance/audit clause remains in requirements.json.\n\n'
    text+='| Work package | Locally verified | Implemented, live validation pending | External review blocked | Engineering pending |\n|---|---:|---:|---:|---:|\n'
    for wp,stats in sorted(by_package.items()):
        text+='| '+wp+' | '+' | '.join(str(stats[s]) for s in ['locally_verified','implemented_not_live_verified','blocked_external_review','pending_implementation'])+' |\n'
    text+='\nInspect each requirement ID in requirements.json for evidence hashes, validation, blockers and exact next action. No unverified record is promoted. Full project gate passes only when all 900 acceptance obligations are verified.\n'
    atomic(BASE/'ACCEPTANCE_MATRIX.md',text)
    return result


if __name__=='__main__':
    print(json.dumps(audit_requirements(),indent=2))
