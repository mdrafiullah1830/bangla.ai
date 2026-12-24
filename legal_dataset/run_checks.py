"""Reproducible offline checks; expected blocking outcomes are asserted explicitly."""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from .policy import ROOT,atomic,digest,now


def main():
    base=ROOT/'staging/legal_dataset/evidence'
    tests=[('new_tests','legal_dataset/tests'),('parallel_regression','staging/parallel/tests'),
           ('constitution_regression','staging/constitution/tests'),('automation_regression','automation/tests')]
    runs=[];failed=False
    for name,folder in tests:
        started=time.monotonic()
        process=subprocess.run([sys.executable,'-m','unittest','discover','-s',folder,'-v'],cwd=ROOT,capture_output=True,text=True,timeout=60)
        text=process.stdout+process.stderr
        atomic(base/(name+'.txt'),text)
        count=re.search(r'Ran (\d+) tests?',text)
        ok=process.returncode==0 and text.rstrip().endswith('OK')
        failed|=not ok
        runs.append(dict(command=['python3','-m','unittest','discover','-s',folder,'-v'],exit_code=process.returncode,
                         expected_exit=0,matched=ok,tests=int(count[1]) if count else None,elapsed_seconds=round(time.monotonic()-started,3)))
    commands=[(['doctor'],0),(['discover'],0),(['resume'],0),(['extract'],0),(['normalize'],0),(['link'],0),
              (['annotate'],0),(['index-existing'],0),(['split'],2),(['conflicts'],0),(['duplicates'],0),(['prepare-qa'],0),
              (['abstention-probes'],0),(['lookup','--date','2020-01-01','--jurisdiction','BD','--provision','UNKNOWN'],0),
              (['validate','--strict'],2),(['audit'],0),(['export','--version','legal-candidate-v1'],2),
              (['overlaps'],0),(['glossary','--term','UNKNOWN','--law','UNKNOWN','--date','2020-01-01'],0),
              (['report'],0),(['status'],0)]
    for i,(args,expected) in enumerate(commands):
        started=time.monotonic()
        process=subprocess.run([sys.executable,'-m','legal_dataset',*args],cwd=ROOT,capture_output=True,text=True,timeout=60)
        atomic(base/f'cli-{i:02}-{args[0]}.json',dict(command=['python3','-m','legal_dataset',*args],exit_code=process.returncode,
                                                   expected_exit=expected,stdout=process.stdout,stderr=process.stderr))
        ok=process.returncode==expected
        failed|=not ok
        runs.append(dict(command=['python3','-m','legal_dataset',*args],exit_code=process.returncode,expected_exit=expected,
                         matched=ok,elapsed_seconds=round(time.monotonic()-started,3)))
    protected=json.loads((ROOT/'staging/legal_dataset/protected_manifest.json').read_text())
    changed=[r['path'] for r in protected if not (ROOT/r['path']).is_file() or digest((ROOT/r['path']).read_bytes())!=r['sha256']]
    atomic(base/'protected_integrity.json',dict(checked_at=now(),files=len(protected),changed=changed,valid=not changed))
    failed|=bool(changed)
    summary=dict(created_at=now(),checks_matched_expected=not failed,total_tests=sum(r.get('tests') or 0 for r in runs),
                 runs=runs,protected_files=len(protected),protected_changed=changed,release_ready=False,
                 expected_blockers=['unresolved acquisition/reuse rights','inherited split conflicts','qualified legal/privacy/safety review pending'])
    atomic(base/'execution.json',summary)
    print(json.dumps({k:summary[k] for k in ('checks_matched_expected','total_tests','protected_files','protected_changed','release_ready')},indent=2))
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
