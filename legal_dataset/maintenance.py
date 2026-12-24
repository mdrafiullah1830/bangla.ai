"""Reversible metadata migration and explicit, state-local retention operations."""
import json
import os
import re
import shutil
import sqlite3
from pathlib import Path

from .policy import atomic,contained,digest,now,stable_id
from .resources import check_disk


def backup(store):
    check_disk(store.root,store.settings.get('min_free_bytes',200000000),(store.root/'state.sqlite').stat().st_size*2)
    bid=stable_id('backup',store.run_id,now());folder=store.root/'backups';folder.mkdir(exist_ok=True,mode=0o700)
    target=contained(folder,bid+'.sqlite');dest=sqlite3.connect(target)
    try:store.db.backup(dest)
    finally:dest.close()
    os.chmod(target,0o600)
    result=dict(id=bid,schema=store.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0],
                created_at=now(),sha256=digest(target.read_bytes()),bytes=target.stat().st_size,raw_files_copied=False)
    atomic(folder/(bid+'.json'),result)
    return result


def restore(store,backup_id):
    if not re.fullmatch(r'backup-[0-9a-f]{24}',backup_id):raise ValueError('invalid_backup_id')
    folder=store.root/'backups';manifest=json.loads(contained(folder,backup_id+'.json').read_text())
    path=contained(folder,backup_id+'.sqlite')
    if digest(path.read_bytes())!=manifest['sha256']:raise ValueError('backup_checksum_failed')
    source=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);source.row_factory=sqlite3.Row
    try:
        version=source.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0]
        if version not in ('1','2'):raise ValueError('unsupported_backup_schema')
        if source.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('backup_integrity_failed')
        for a in source.execute('SELECT * FROM artifacts'):store.artifact_bytes(a)
        before=backup(store)
        source.backup(store.db)
    finally:source.close()
    store.event('restore','metadata_backup_restored',item_id=backup_id)
    return dict(restored=backup_id,rollback_backup=before['id'],schema=version,originals_modified=False)


def migrate(store,target):
    if target not in (1,2):raise ValueError('unsupported_migration_target')
    current=int(store.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0])
    if current==target:return dict(status='already_current',schema=current)
    saved=backup(store)
    operation='CREATE INDEX IF NOT EXISTS queue_partition_resume ON queue(source_id,year,category,state)' if target==2 else 'DROP INDEX IF EXISTS queue_partition_resume'
    with store.db:
        store.db.execute(operation)
        store.db.execute("UPDATE meta SET value=? WHERE key='schema'",(str(target),))
    result=dict(status='migrated',from_schema=current,to_schema=target,backup_id=saved['id'],
                reverse_command=f'python3 -m legal_dataset migrate --target {current}',data_rewritten=False)
    atomic(store.root/'reports/last_migration.json',result)
    store.event('migrate','reversible_index_migration_applied')
    return result


def retention_plan(store,artifact_ids,reason):
    if reason not in ('permission_withdrawn','prohibited_content','retention_expired'):raise ValueError('invalid_retention_reason')
    artifacts=[];blocked=[]
    for aid in sorted(set(artifact_ids)):
        a=store.db.execute('SELECT id,sha256 FROM artifacts WHERE id=?',(aid,)).fetchone()
        if not a:raise ValueError('unknown_retention_artifact')
        artifacts.append(dict(id=aid,sha256=a['sha256']))
        if any(r[0] not in artifact_ids for r in store.db.execute('SELECT id FROM artifacts WHERE parent_id=?',(aid,))):
            blocked.append('artifact_has_retained_children')
        for folder in (store.root/'releases').iterdir():
            if folder.name.startswith('.partial') and any(folder.iterdir()):blocked.append('partial_exports_require_review')
            if (folder/'manifest.json').exists():
                m=json.loads((folder/'manifest.json').read_text())
                if a['sha256'] in m.get('input_revisions',[]):blocked.append('artifact_referenced_by_immutable_release')
        for p in (store.root/'backups').glob('*.sqlite') if (store.root/'backups').exists() else []:
            conn=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
            try:
                if conn.execute('SELECT 1 FROM artifacts WHERE id=?',(aid,)).fetchone():blocked.append('artifact_retained_in_backup')
            finally:conn.close()
    if not artifacts:raise ValueError('empty_retention_plan')
    body=dict(artifacts=artifacts,reason=reason,blockers=sorted(set(blocked)),scope='new_pipeline_state_only',created_at=now())
    pid=stable_id('purge-plan',json.dumps(body,sort_keys=True));body['id']=pid
    atomic(store.root/'quarantine'/(pid+'.json'),body)
    return body


def purge(store,plan_id,apply=False):
    if not re.fullmatch(r'purge-plan-[0-9a-f]{24}',plan_id):raise ValueError('invalid_retention_plan_id')
    path=contained(store.root/'quarantine',plan_id+'.json');plan=json.loads(path.read_text())
    check=retention_plan(store,[a['id'] for a in plan['artifacts']],plan['reason'])
    if check['artifacts']!=plan['artifacts']:raise ValueError('retention_plan_changed')
    if check['blockers']:raise ValueError('retention_blocked_by_retained_references')
    if not apply:return dict(status='dry_run',artifact_ids=[a['id'] for a in plan['artifacts']],requires_explicit_apply=True)
    # No filename/source text from the plan is ever interpreted as a deletion target.
    docs=[];raw_paths=[]
    for a in plan['artifacts']:
        docs.extend(r[0] for r in store.db.execute('SELECT id FROM documents WHERE artifact_id=?',(a['id'],)))
        raw_paths.append(store.db.execute('SELECT path FROM artifacts WHERE id=?',(a['id'],)).fetchone()[0])
    for row in store.db.execute('SELECT document_id,data FROM annotations'):
        if row['document_id'] not in docs and any(e.get('document_id') in docs for e in json.loads(row['data']).get('evidence',[]) or []):
            raise ValueError('retention_has_dependent_annotations')
    store.db.execute('PRAGMA secure_delete=ON')
    with store.db:
        for did in docs:
            for table in ('annotations','segments','document_history'):
                store.db.execute('DELETE FROM '+table+' WHERE document_id=?',(did,))
            store.db.execute('DELETE FROM documents WHERE id=?',(did,))
        for a in plan['artifacts']:
            store.db.execute('UPDATE queue SET artifact_id=NULL,state=\'blocked\',error=\'retention_removed\' WHERE artifact_id=?',(a['id'],))
            store.db.execute('DELETE FROM artifact_metadata_history WHERE artifact_id=?',(a['id'],))
            store.db.execute('DELETE FROM artifacts WHERE id=?',(a['id'],))
    for raw in raw_paths:
        if not store.db.execute('SELECT 1 FROM artifacts WHERE path=?',(raw,)).fetchone():contained(store.root,raw).unlink(missing_ok=True)
    for folder in (store.root/'staging/ocr').glob('*') if (store.root/'staging/ocr').exists() else []:
        candidate=folder/'candidate.json'
        if candidate.exists() and json.loads(candidate.read_text()).get('artifact_id') in {a['id'] for a in plan['artifacts']}:
            shutil.rmtree(contained(store.root,str(folder.relative_to(store.root))))
    qa=store.root/'staging/qa_candidates.jsonl'
    if qa.exists():
        keep=[json.loads(line) for line in qa.read_text().splitlines() if line]
        atomic(qa,''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in keep if r.get('document_id') not in docs))
    result=dict(status='removed',plan_id=plan_id,artifacts=len(plan['artifacts']),documents=len(docs),reason=plan['reason'],
                removed_content_retained_in_audit=False,original_source_files_modified=False,
                storage_guarantee='Logical removal with SQLite secure_delete; filesystem forensic erasure is not certified.')
    store.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    store.db.execute('VACUUM')
    store.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    atomic(store.root/'quarantine'/(plan_id+'-result.json'),result)
    store.event('retention','state_local_content_removed',item_id=plan_id)
    return result
