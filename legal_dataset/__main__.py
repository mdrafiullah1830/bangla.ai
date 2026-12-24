"""Run `python3 -m legal_dataset --help`. No training or provider calls."""
import argparse
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime,timezone
from pathlib import Path

from .acquire import collect
from .extract import discover_links, run_extract, run_normalize
from .legal import ENTITY_FIELDS, near_duplicates, run_annotate, run_link, skeleton, temporal_lookup
from .policy import DEFAULT_CONFIG, DEFAULT_STATE, ROOT, VERSION, atomic, contained, digest, load_config, now
from .quality import assign_splits, existing_indexes, validate_all
from .release import check_release, export, rag_query
from .report import report
from .review import apply_reviews
from .ocr import capabilities, run_ocr
from .prepare import abstention_probes, evaluate, prepare_qa
from .minimize import minimize
from .conflicts import run as run_conflicts
from .storage import Store
from .analysis_tools import agreement,glossary,resolve_citations,risk_screen,validate_aliases
from .inventory import parse_page,remember,filter_urls,boundary_urls,import_partitions
from .maintenance import backup,migrate,restore,retention_plan,purge
from .resources import summary as resource_summary,storage_estimate
from .similarity import calibration,overlap_audit
from .handoff import review_queue


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def doctor(store, settings, sources):
    dependencies={}
    for name in ('pypdf','jsonschema'):
        found=importlib.util.find_spec(name) is not None
        dependencies[name]=dict(available=found,version=importlib.metadata.version(name) if found else None)
    result=dict(schema_version=VERSION,python=sys.version.split()[0],cpu_count=os.cpu_count(),
                disk_free_bytes=shutil.disk_usage(store.root).free,dependencies=dependencies,
                optional_ocr=capabilities(),
                sources=len(sources),approved_for_acquisition=sum(s.permission['status']=='approved' for s in sources.values()),
                approved_for_export=sum(s.export_allowed() for s in sources.values()),
                settings=settings,resources=resource_summary(store.root),training_started=False,network='allowlist_and_policy_gated',
                state_schema=int(store.db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0]))
    isolated=ROOT/'staging/legal_dataset/.venv/bin/python'
    if isolated.exists():
        probe=subprocess.run([str(isolated),'-c','from importlib.metadata import version; print(version("pypdf"))'],capture_output=True,text=True,timeout=10)
        result['isolated_pdf_runtime']=dict(version=probe.stdout.strip() if probe.returncode==0 else None,
                                            expected_version='7.4.2',ready=probe.returncode==0 and probe.stdout.strip()=='7.4.2')
    else:
        result['isolated_pdf_runtime']=dict(ready=False,reason='Install the pinned optional PDF dependency in the isolated venv.')
    atomic(store.root/'reports/doctor.json',result)
    return result


def discover(store,sources,settings,source_id=None,year=None,live=False,category=None,recheck=False,date_start=None,date_end=None):
    selected=[sources[source_id]] if source_id else list(sources.values())
    for s in selected:
        for url in s.seeds:
            # A seed is not automatically a publication from the requested year.
            store.enqueue(s,url,kind='listing',year=None,category=s.source_type,limit=settings['max_frontier'])
        if recheck:
            with store.db:
                for url in boundary_urls(store,s.source_id):
                    store.db.execute("UPDATE queue SET state='pending',not_before=NULL WHERE source_id=? AND url=? AND state='completed'",(s.source_id,url))
    acquired=collect(store,sources,settings,source_id=source_id) if live else 0
    run_extract(store,sources,source_id)
    found=0
    for d in store.documents(source_id):
        s=sources[d['source_id']]
        for link in discover_links(s,d,d['source_url']):
            if store.enqueue(s,link['url'],link['kind'],parent=d['id'],category=s.source_type,limit=settings['max_frontier']):
                found+=1
        a=store.db.execute('SELECT * FROM artifacts WHERE id=?',(d['artifact_id'],)).fetchone()
        is_listing=store.db.execute("SELECT 1 FROM queue WHERE artifact_id=? AND kind='listing'",(d['artifact_id'],)).fetchone()
        if is_listing and a['mime'] in ('text/html','application/xhtml+xml'):
            page=parse_page(store.artifact_bytes(a),s,d['source_url']);observed=remember(store,s,d['source_url'],page)
            if observed['template_drift']:continue
            for url in page['next_pages']:
                store.enqueue(s,url,kind='listing',parent=d['id'],limit=settings['max_frontier'])
            for url in filter_urls(page,s,year,category,date_start,date_end):
                store.enqueue(s,url,kind='listing',parent=d['id'],year=year,category=category,limit=settings['max_frontier'])
    store.event('discover','discovery_pass_completed',source_id)
    return dict(seed_sources=len(selected),link_candidates_seen=found,attempted_items=acquired,
                year_filter=year,year_filter_note='Unknown publication years remain unclassified; no synthetic year-filter URLs are generated.',
                inventory_complete=False)


def import_existing(store,sources,manifest_path,source_id):
    obj=json.loads(Path(manifest_path).read_text())
    files=obj.get('files')
    if not isinstance(files,list):
        raise ValueError('invalid_existing_manifest')
    source=sources[source_id]
    count=0
    for item in files:
        # Never read arbitrary files or credentials through a manifest.
        p=contained(ROOT,item['path'])
        if not any((ROOT/x).resolve() in p.parents for x in ('staging/constitution/source','staging/constitution/review_sources')):
            raise ValueError('existing_import_path_not_approved')
        url=source.allows(item['url'])
        if p.suffix.lower() not in ('.html','.pdf','.txt') or p.stat().st_size>source.max_bytes:
            raise ValueError('existing_import_type_or_size')
        data=p.read_bytes()
        if digest(data)!=item['sha256'] or len(data)!=item['bytes']:
            raise ValueError('existing_manifest_integrity_failure')
        mime={'.html':'text/html','.pdf':'application/pdf','.txt':'text/plain'}[p.suffix.lower()]
        if mime=='application/pdf' and not data.startswith(b'%PDF-'):
            raise ValueError('existing_pdf_signature_mismatch')
        captured=item.get('retrieved_at') or obj.get('retrieved_at') or obj.get('retrieved_at_utc')
        if not captured:
            raise ValueError('existing_source_retrieval_timestamp_required')
        dt=datetime.fromisoformat(captured)
        if not dt.tzinfo or dt>datetime.now(timezone.utc):
            raise ValueError('invalid_existing_retrieval_timestamp')
        aid=store.add_artifact(source_id,url,data,mime,'existing_local_review_only',retrieved_at=captured)
        store.event('import-existing','existing_local_reference_processed',source_id,aid)
        count+=1
    return dict(artifacts_reused=count,remote_fetches=0,rights_approved=False,
                retention_basis='User requested local processing of pre-existing published snapshots; copies remain private review candidates.')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,default=DEFAULT_CONFIG)
    parser.add_argument('--state',type=Path,default=DEFAULT_STATE)
    parser.add_argument('--format',action='append',choices=['jsonl','text'],dest='formats')
    parser.add_argument('--language',action='append',choices=['bn','en','mixed','und'],dest='languages')
    subs=parser.add_subparsers(dest='command',required=True)
    for name in ('init','doctor','status','report','audit','index-existing','split','duplicates','conflicts','prepare-qa','abstention-probes','backup','overlaps','review-queue'):
        subs.add_parser(name)
    for name in ('discover','collect','extract','normalize','link','annotate','resume','refresh'):
        p=subs.add_parser(name)
        p.add_argument('--source')
        if name in ('discover','collect','resume','refresh'):
            p.add_argument('--year',type=int)
            p.add_argument('--category')
        if name=='discover':
            p.add_argument('--live',action='store_true')
            p.add_argument('--recheck-boundaries',action='store_true')
            p.add_argument('--date-start');p.add_argument('--date-end')
        if name=='resume':
            p.add_argument('--retry-permissions',action='store_true')
        if name=='collect':
            p.add_argument('--item')
        if name=='extract':
            p.add_argument('--year',type=int)
            p.add_argument('--artifact')
            p.add_argument('--rerun',action='store_true')
            p.add_argument('--workers',type=int,choices=range(1,5))
        if name=='annotate':
            p.add_argument('--file',type=Path)
    p=subs.add_parser('import-existing');p.add_argument('--manifest',required=True,type=Path);p.add_argument('--source',required=True)
    p=subs.add_parser('review');p.add_argument('--file',required=True,type=Path)
    p=subs.add_parser('redact');p.add_argument('--file',required=True,type=Path)
    p=subs.add_parser('ocr');p.add_argument('--artifact',required=True);p.add_argument('--page',required=True,type=int)
    p=subs.add_parser('evaluate');p.add_argument('--predictions',required=True,type=Path);p.add_argument('--gold',required=True,type=Path)
    p=subs.add_parser('validate');p.add_argument('--strict',action='store_true')
    p=subs.add_parser('export');p.add_argument('--version',required=True)
    p=subs.add_parser('lookup');p.add_argument('--date',required=True);p.add_argument('--jurisdiction',required=True);p.add_argument('--provision',required=True)
    p=subs.add_parser('schema');p.add_argument('--entity',choices=sorted(ENTITY_FIELDS),required=True)
    p=subs.add_parser('rag-query');p.add_argument('--release',required=True,type=Path);p.add_argument('--query',required=True);p.add_argument('--date');p.add_argument('--jurisdiction');p.add_argument('--language',choices=['bn','en','mixed'])
    p=subs.add_parser('release-audit');p.add_argument('--release',required=True,type=Path)
    p=subs.add_parser('inventory-import');p.add_argument('--file',required=True,type=Path)
    p=subs.add_parser('resolve');p.add_argument('--aliases',required=True,type=Path);p.add_argument('--date',required=True)
    p=subs.add_parser('glossary');p.add_argument('--term',required=True);p.add_argument('--law',required=True);p.add_argument('--date',required=True)
    p=subs.add_parser('agreement');p.add_argument('--first',required=True,type=Path);p.add_argument('--second',required=True,type=Path);p.add_argument('--threshold',type=float,default=.95);p.add_argument('--minimum-items',type=int,default=20)
    p=subs.add_parser('similarity-calibrate');p.add_argument('--file',required=True,type=Path);p.add_argument('--threshold',type=float,default=.9)
    p=subs.add_parser('risk-screen');p.add_argument('--file',required=True,type=Path);p.add_argument('--minimum-group',type=int,default=5)
    p=subs.add_parser('migrate');p.add_argument('--target',type=int,choices=[1,2],required=True)
    p=subs.add_parser('restore');p.add_argument('--backup',required=True);p.add_argument('--apply',action='store_true')
    p=subs.add_parser('retention-plan');p.add_argument('--artifact',required=True,action='append');p.add_argument('--reason',required=True,choices=['permission_withdrawn','prohibited_content','retention_expired'])
    p=subs.add_parser('purge');p.add_argument('--plan',required=True);p.add_argument('--apply',action='store_true')
    args=parser.parse_args(argv)
    # State must remain inside the new staging area or system temporary directories.
    state=args.state.resolve()
    approved=[(ROOT/'staging/legal_dataset').resolve(),Path('/private/tmp').resolve(),Path('/tmp').resolve()]
    if os.environ.get('TMPDIR'):
        approved.append(Path(os.environ['TMPDIR']).resolve())
    if not any(p in state.parents for p in approved):
        parser.error('State must be a subdirectory of staging/legal_dataset or the system temporary directory.')
    store=None
    try:
        settings,sources=load_config(args.config)
        if args.formats:settings['output_formats']=args.formats
        if args.languages:settings['languages']=args.languages
        source=getattr(args,'source',None)
        if source and source not in sources:
            raise ValueError('unknown_source_id')
        year=getattr(args,'year',None)
        if year and not 1800<=year<=2100:
            raise ValueError('invalid_year')
        for field in ('date_start','date_end'):
            value=getattr(args,field,None)
            if value and datetime.fromisoformat(value).date().isoformat()!=value:raise ValueError('invalid_filter_date')
        if getattr(args,'date_start',None) and getattr(args,'date_end',None) and args.date_start>args.date_end:
            raise ValueError('invalid_filter_date_interval')
        store=Store(state)
        store.settings=settings
        with store.lock():
            command=args.command
            result=None;code=0
            if command in ('init','doctor'):
                result=doctor(store,settings,sources)
            elif command in ('report','status'):
                result=report(store,sources,settings)
                if command=='status':
                    result={k:result[k] for k in ('queue_total','queue_states','artifacts','documents','segments','training_eligible','readiness')}
            elif command=='discover':
                result=discover(store,sources,settings,source,year,args.live,args.category,args.recheck_boundaries,args.date_start,args.date_end)
            elif command=='collect':
                result=dict(attempted=collect(store,sources,settings,source,year,args.item,category=args.category))
            elif command=='resume':
                result=dict(recovered=store.recover(source,args.retry_permissions),attempted=collect(store,sources,settings,source,year,category=args.category))
            elif command=='refresh':
                with store.db:
                    q="UPDATE queue SET state='pending',not_before=NULL WHERE state='completed'"
                    clauses=[];values=[]
                    if source:clauses.append('source_id=?');values.append(source)
                    if year:clauses.append('year=?');values.append(year)
                    if args.category:clauses.append('category=?');values.append(args.category)
                    if clauses:q+=' AND '+' AND '.join(clauses)
                    result=dict(queued_for_conditional_refresh=store.db.execute(q,values).rowcount)
            elif command=='extract':
                result=dict(extracted=run_extract(store,sources,source,args.artifact,args.rerun,args.workers,year))
            elif command=='normalize':
                result=dict(normalized=run_normalize(store,source))
            elif command=='link':
                result=dict(unresolved_reference_candidates=run_link(store,source))
            elif command=='annotate':
                entities=json.loads(args.file.read_text()) if args.file else None
                if entities is not None and not isinstance(entities,list):
                    raise ValueError('annotation_file_must_be_json_array')
                result=dict(annotation_records=run_annotate(store,source,entities))
            elif command=='import-existing':
                result=import_existing(store,sources,args.manifest,source)
            elif command=='review':
                result=dict(reviews_imported=apply_reviews(store,json.loads(args.file.read_text())))
            elif command=='redact':
                result=dict(minimized_pending_review=minimize(store,json.loads(args.file.read_text())))
            elif command=='ocr':
                result=run_ocr(store,args.artifact,args.page)
            elif command=='prepare-qa':
                result=prepare_qa(store,sources)
            elif command=='abstention-probes':
                probes=abstention_probes()
                atomic(store.root/'staging/abstention_probes.json',probes)
                result=dict(synthetic_unreviewed_probes=len(probes),training_eligible=0)
            elif command=='evaluate':
                result=evaluate(json.loads(args.predictions.read_text()),json.loads(args.gold.read_text()))
                atomic(store.root/'reports/evaluation.json',result)
            elif command=='index-existing':
                result=existing_indexes(store)
                atomic(store.root/'reports/inherited_splits.json',result)
                result={**result,'conflicts':len(result['conflicts'])}
            elif command=='split':
                result=dict(assigned=assign_splits(store,settings))
            elif command=='duplicates':
                pairs=near_duplicates(store.documents())
                atomic(store.root/'reports/near_duplicates.json',pairs)
                result=dict(review_pairs=len(pairs),automatic_merges=0)
            elif command=='conflicts':
                result=run_conflicts(store)
            elif command=='validate':
                result=validate_all(store,sources)
                code=2 if args.strict and not result['release_ready'] else 0
                result={k:result[k] for k in ('documents','eligible','release_ready','semantic_verification')}
            elif command=='audit':
                result=store.audit();code=0 if result['valid'] else 2
            elif command=='review-queue':
                result=review_queue(store,sources)
            elif command=='export':
                result=export(store,sources,args.version);code=2 if result['status']=='blocked' else 0
            elif command=='lookup':
                entities=[json.loads(r[0]) for r in store.db.execute('SELECT data FROM annotations')]
                versions=[e for e in entities if e.get('entity_type')=='provision' and e.get('review_status')=='accept' and e.get('reviewer_category')=='qualified_legal']
                result=temporal_lookup(versions,args.date,args.jurisdiction,args.provision)
            elif command=='schema':
                result=skeleton(args.entity)
            elif command=='rag-query':
                result=rag_query(args.release,args.query,args.jurisdiction,args.date,args.language)
            elif command=='release-audit':
                result=check_release(args.release);code=0 if result['valid'] else 2
            elif command=='inventory-import':
                result=dict(partitions_imported=import_partitions(store,sources,json.loads(args.file.read_text())))
            elif command=='resolve':
                aliases=json.loads(args.aliases.read_text());entities=[json.loads(r[0]) for r in store.db.execute('SELECT data FROM annotations')]
                validate_aliases(aliases,{d['id']:d for d in store.documents()})
                records=[]
                for d in store.documents():
                    d['citation_candidates']=resolve_citations(d,entities,aliases,args.date);records.append(d)
                store.save_batch(records,'citation_registry_checked')
                result=dict(resolved=sum(c['target_id'] is not None for d in records for c in d['citation_candidates']))
            elif command=='glossary':
                result=glossary([json.loads(r[0]) for r in store.db.execute('SELECT data FROM annotations')],args.term,args.law,args.date)
            elif command=='agreement':
                result=agreement(json.loads(args.first.read_text()),json.loads(args.second.read_text()),args.threshold,args.minimum_items)
                atomic(store.root/'reports/agreement.json',result)
            elif command=='similarity-calibrate':
                result=calibration(json.loads(args.file.read_text()),args.threshold);atomic(store.root/'reports/similarity_calibration.json',result)
            elif command=='overlaps':
                result=overlap_audit(store.documents());atomic(store.root/'reports/overlaps.json',result)
            elif command=='risk-screen':
                inputs=json.loads(args.file.read_text());known={d['id']:d for d in store.documents()}
                if any(r['id'] not in known for r in inputs):raise ValueError('privacy_record_unknown')
                result=risk_screen(inputs,args.minimum_group)
                for did in result['risky_ids']:
                    d=known[did];d['reidentification_review_required']=True;d['excluded_from_training']=True;store.save_document(d,'privacy_risk_hold')
                atomic(store.root/'reports/privacy_risk.json',result)
            elif command=='backup':result=backup(store)
            elif command=='migrate':result=migrate(store,args.target)
            elif command=='restore':result=restore(store,args.backup) if args.apply else dict(status='dry_run',backup_id=args.backup,requires_explicit_apply=True)
            elif command=='retention-plan':result=retention_plan(store,args.artifact,args.reason)
            elif command=='purge':result=purge(store,args.plan,args.apply)
            emit(result)
            return code
    except (OSError,ValueError,KeyError,TypeError) as exc:
        # Controlled codes only, never raw parser or network exception contents.
        message=str(exc) if type(exc) is ValueError else 'configuration_or_io_failure'
        if len(message)>100 or not message.replace('_','').isalnum():
            message='configuration_or_processing_failure'
        emit(dict(status='error',code=message))
        return 2
    finally:
        if store:store.close()


if __name__=='__main__':
    sys.exit(main())
