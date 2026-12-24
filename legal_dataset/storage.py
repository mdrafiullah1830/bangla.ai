"""Transactional queue, immutable artifacts and audit events (schema 1)."""
import fcntl
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .policy import atomic, contained, digest, now, stable_id

SCHEMA = '''
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS queue(
 id TEXT PRIMARY KEY,source_id TEXT NOT NULL,url TEXT NOT NULL,kind TEXT NOT NULL,
 parent_id TEXT,year INTEGER,category TEXT,state TEXT NOT NULL DEFAULT 'pending',
 attempts INTEGER NOT NULL DEFAULT 0,lease_until TEXT,error TEXT,not_before TEXT,
 artifact_id TEXT,discovered_at TEXT NOT NULL,UNIQUE(source_id,url));
CREATE TABLE IF NOT EXISTS artifacts(
 id TEXT PRIMARY KEY,source_id TEXT NOT NULL,url TEXT NOT NULL,sha256 TEXT NOT NULL,
 path TEXT NOT NULL,bytes INTEGER NOT NULL,mime TEXT NOT NULL,retrieved_at TEXT NOT NULL,
 etag TEXT,last_modified TEXT,parent_id TEXT,origin TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS documents(
 id TEXT PRIMARY KEY,artifact_id TEXT NOT NULL REFERENCES artifacts(id),
 source_id TEXT NOT NULL,manifestation_id TEXT NOT NULL,revision_id TEXT NOT NULL,
 stage TEXT NOT NULL,data TEXT NOT NULL,UNIQUE(artifact_id));
CREATE TABLE IF NOT EXISTS segments(
 id TEXT PRIMARY KEY,document_id TEXT NOT NULL REFERENCES documents(id),
 ordinal INTEGER NOT NULL,data TEXT NOT NULL,UNIQUE(document_id,ordinal));
CREATE TABLE IF NOT EXISTS annotations(
 id TEXT PRIMARY KEY,document_id TEXT NOT NULL REFERENCES documents(id),data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS document_history(
 id TEXT PRIMARY KEY,document_id TEXT NOT NULL,stage TEXT NOT NULL,data TEXT NOT NULL,recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS artifact_metadata_history(
 id TEXT PRIMARY KEY,artifact_id TEXT NOT NULL,data TEXT NOT NULL,recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS splits(
 group_id TEXT PRIMARY KEY,split TEXT NOT NULL,origin TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS heldout(kind TEXT NOT NULL,value TEXT NOT NULL,PRIMARY KEY(kind,value));
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY,run_id TEXT NOT NULL,stage TEXT NOT NULL,source_id TEXT,
 item_id TEXT,code TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS host_budget(host TEXT PRIMARY KEY,last_request REAL NOT NULL);
CREATE TABLE IF NOT EXISTS measurements(
 id INTEGER PRIMARY KEY,run_id TEXT NOT NULL,stage TEXT NOT NULL,source_id TEXT,items INTEGER NOT NULL,
 elapsed_seconds REAL NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS listing_history(
 id TEXT PRIMARY KEY,source_id TEXT NOT NULL,url TEXT NOT NULL,body_hash TEXT NOT NULL,template_hash TEXT NOT NULL,
 sequence INTEGER NOT NULL,item_count INTEGER NOT NULL,total_count INTEGER,terminal INTEGER NOT NULL,
 observed_at TEXT NOT NULL,data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS queue_state_source ON queue(state,source_id,year);
CREATE INDEX IF NOT EXISTS documents_source ON documents(source_id,stage);
CREATE INDEX IF NOT EXISTS artifact_hash ON artifacts(sha256);
'''


class Store:
    def __init__(self, folder):
        self.root = Path(folder).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)
        for n in ('raw', 'staging', 'quarantine', 'releases', 'reports'):
            contained(self.root, n).mkdir(exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.root / 'state.sqlite', timeout=10)
        os.chmod(self.root / 'state.sqlite', 0o600)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript(SCHEMA)
        version = self.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()
        if version and version[0] not in ('1','2'):
            raise ValueError('unsupported_database_schema')
        self.db.execute("INSERT OR IGNORE INTO meta VALUES('schema','1')")
        self.db.commit()
        self.run_id = uuid.uuid4().hex
        self.settings={}

    def close(self):
        self.db.close()

    def event(self, stage, code, source_id=None, item_id=None):
        # No URLs, raw document content, arbitrary exception messages or credentials.
        with self.db:
            self.db.execute('INSERT INTO events(run_id,stage,source_id,item_id,code,created_at) VALUES(?,?,?,?,?,?)',
                            (self.run_id, stage, source_id, item_id, code, now()))
            days=self.settings.get('log_retention_days',30);cap=self.settings.get('max_log_events',10000)
            cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
            self.db.execute('DELETE FROM events WHERE created_at<?',(cutoff,))
            self.db.execute('DELETE FROM events WHERE seq NOT IN (SELECT seq FROM events ORDER BY seq DESC LIMIT ?)',(cap,))

    def measure(self,stage,items,elapsed,source_id=None):
        if items<0 or elapsed<0:raise ValueError('invalid_measurement')
        with self.db:
            self.db.execute('INSERT INTO measurements(run_id,stage,source_id,items,elapsed_seconds,created_at) VALUES(?,?,?,?,?,?)',
                            (self.run_id,stage,source_id,items,elapsed,now()))
            cutoff=(datetime.now(timezone.utc)-timedelta(days=self.settings.get('log_retention_days',30))).isoformat()
            self.db.execute('DELETE FROM measurements WHERE created_at<?',(cutoff,))
            self.db.execute('DELETE FROM measurements WHERE id NOT IN (SELECT id FROM measurements ORDER BY id DESC LIMIT ?)',
                            (self.settings.get('max_log_events',10000),))

    @contextmanager
    def lock(self):
        # One CLI writer per state, including all adapters and hosts.
        with (self.root / '.writer.lock').open('a') as f:
            os.chmod(f.name, 0o600)
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as e:
                raise ValueError('another_pipeline_writer_active') from e
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def enqueue(self, source, url, kind='document', parent=None, year=None, category=None, limit=10000):
        url = source.allows(url)
        if kind not in ('listing', 'document'):
            raise ValueError('invalid_queue_kind')
        if self.db.execute('SELECT count(*) FROM queue').fetchone()[0] >= limit:
            self.event('discover', 'frontier_cap', source.source_id)
            return None
        item_id = stable_id('q', source.source_id, url)
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO queue(id,source_id,url,kind,parent_id,year,category,discovered_at) VALUES(?,?,?,?,?,?,?,?)',
                            (item_id, source.source_id, url, kind, parent, year, category, now()))
            existing=self.db.execute('SELECT year,category FROM queue WHERE id=?',(item_id,)).fetchone()
            if year is not None and existing['year'] is not None and existing['year']!=year:
                raise ValueError('conflicting_publication_year')
            if category is not None and existing['category'] not in (None,source.source_type,category):
                raise ValueError('conflicting_document_category')
            self.db.execute('UPDATE queue SET year=COALESCE(year,?),category=COALESCE(category,?) WHERE id=?',(year,category,item_id))
            if category is not None and existing['category']==source.source_type:
                self.db.execute('UPDATE queue SET category=? WHERE id=?',(category,item_id))
        return item_id

    def claim(self, source_id=None, year=None, item_id=None, category=None):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            clauses, args = ["state='pending'", '(not_before IS NULL OR not_before<=?)'], [now()]
            for key, val in [('source_id', source_id), ('year', year), ('id', item_id),('category',category)]:
                if val is not None:
                    clauses.append(key + '=?')
                    args.append(val)
            row = self.db.execute('SELECT * FROM queue WHERE ' + ' AND '.join(clauses) + " ORDER BY CASE kind WHEN 'listing' THEN 0 ELSE 1 END,discovered_at,id LIMIT 1", args).fetchone()
            if row:
                lease = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
                self.db.execute("UPDATE queue SET state='active',attempts=attempts+1,lease_until=? WHERE id=?", (lease, row['id']))
            self.db.commit()
            return dict(row) if row else None
        except BaseException:
            self.db.rollback()
            raise

    def finish(self, item_id, state, code=None, artifact_id=None, not_before=None):
        if state not in ('pending', 'blocked', 'failed', 'completed'):
            raise ValueError('invalid_queue_state')
        with self.db:
            self.db.execute('UPDATE queue SET state=?,error=?,artifact_id=COALESCE(?,artifact_id),not_before=?,lease_until=NULL WHERE id=?',
                            (state, code, artifact_id, not_before, item_id))

    def recover(self, source_id=None, retry_blocked=False):
        params = [now()]
        clause = "state='active' AND lease_until<?"
        if source_id:
            clause += ' AND source_id=?'
            params.append(source_id)
        with self.db:
            n = self.db.execute("UPDATE queue SET state='pending',lease_until=NULL WHERE " + clause, params).rowcount
            if retry_blocked:
                clause = "state='blocked' AND error IN ('acquisition_permission_needs_review','acquisition_permission_expired_or_undated','source_disabled')"
                args = []
                if source_id:
                    clause += ' AND source_id=?'
                    args.append(source_id)
                n += self.db.execute("UPDATE queue SET state='pending',error=NULL WHERE " + clause, args).rowcount
        return n

    def add_artifact(self, source_id, url, data, mime, origin, etag=None, modified=None, parent=None, retrieved_at=None):
        if origin=='existing_local_review_only' and not retrieved_at:
            raise ValueError('existing_source_retrieval_timestamp_required')
        h = digest(data)
        artifact_id = stable_id('artifact', source_id, url, h)
        path = 'raw/' + h
        target = contained(self.root, path)
        if target.exists() and digest(target.read_bytes()) != h:
            raise ValueError('existing_artifact_corrupt')
        if not target.exists():
            temp = target.with_suffix('.part-' + self.run_id)
            try:
                with temp.open('xb') as f:
                    os.chmod(temp, 0o600)
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                temp.replace(target)
            finally:
                temp.unlink(missing_ok=True)
        with self.db:
            if origin=='existing_local_review_only' and not retrieved_at:
                raise ValueError('existing_source_retrieval_timestamp_required')
            captured=retrieved_at or now()
            previous=self.db.execute('SELECT * FROM artifacts WHERE id=?',(artifact_id,)).fetchone()
            if previous and retrieved_at and previous['retrieved_at']!=retrieved_at:
                history=json.dumps(dict(previous),sort_keys=True)
                self.db.execute('INSERT OR IGNORE INTO artifact_metadata_history VALUES(?,?,?,?)',
                                (stable_id('artifact-history',artifact_id,history),artifact_id,history,now()))
                self.db.execute('UPDATE artifacts SET retrieved_at=? WHERE id=?',(retrieved_at,artifact_id))
            self.db.execute('INSERT OR IGNORE INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                            (artifact_id, source_id, url, h, path, len(data), mime, captured, etag, modified, parent, origin))
        return artifact_id

    def artifact_bytes(self, row):
        p = contained(self.root, row['path'])
        data = p.read_bytes()
        if len(data) != row['bytes'] or digest(data) != row['sha256']:
            raise ValueError('artifact_integrity_failure')
        return data

    def save_document(self, data, stage):
        with self.db:
            self._save_document(data,stage)

    def _save_document(self,data,stage):
        serialized=json.dumps(data,ensure_ascii=False)
        previous=self.db.execute('SELECT data,stage FROM documents WHERE id=?',(data['id'],)).fetchone()
        if previous and previous['data']!=serialized:
            history_id=stable_id('history',data['id'],previous['data'])
            self.db.execute('INSERT OR IGNORE INTO document_history VALUES(?,?,?,?,?)',
                            (history_id,data['id'],previous['stage'],previous['data'],now()))
        self.db.execute('INSERT INTO documents VALUES(?,?,?,?,?,?,?) ON CONFLICT(artifact_id) DO UPDATE SET stage=excluded.stage,data=excluded.data',
                        (data['id'],data['artifact_id'],data['source_id'],data['manifestation_id'],data['revision_id'],stage,serialized))

    def save_batch(self,documents,stage):
        with self.db:
            for data in documents:self._save_document(data,stage)

    def documents(self, source_id=None):
        # Keyset batches remain stable while stage/data columns are updated by the caller.
        last=''
        while True:
            q='SELECT id,data FROM documents WHERE id>?';params=[last]
            if source_id:q+=' AND source_id=?';params.append(source_id)
            rows=self.db.execute(q+' ORDER BY id LIMIT 10',params).fetchall()
            if not rows:break
            for row in rows:
                last=row['id'];yield json.loads(row['data'])

    def audit(self):
        errors, known = [], set()
        for row in self.db.execute('SELECT * FROM artifacts'):
            known.add(row['path'])
            try:
                self.artifact_bytes(row)
            except (ValueError, OSError):
                errors.append(dict(id=row['id'], rule='missing_or_altered_raw'))
        orphaned = [str(p.relative_to(self.root)) for p in (self.root / 'raw').iterdir() if str(p.relative_to(self.root)) not in known]
        for row in self.db.execute('PRAGMA foreign_key_check'):
            errors.append(dict(rule='foreign_key_failure', table=row[0]))
        # Parent links must reference retained artifacts and cannot form cycles.
        parents = {r['id']: r['parent_id'] for r in self.db.execute('SELECT id,parent_id FROM artifacts')}
        for k in parents:
            seen, cur = set(), k
            while cur:
                if cur in seen or cur not in parents:
                    errors.append(dict(id=k, rule='lineage_cycle_or_missing_parent'))
                    break
                seen.add(cur)
                cur = parents[cur]
        return dict(valid=not errors and not orphaned, errors=errors, orphaned_artifacts=orphaned)
