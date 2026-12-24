"""Behavioral coverage for remaining engineering obligations; all fixtures are synthetic."""
import copy
import json
import os
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch

from legal_dataset.tests import test_pipeline as fixtures
from legal_dataset.policy import load_config,DEFAULT_CONFIG,digest
from legal_dataset.storage import Store
from legal_dataset.extract import extract_html,run_extract,run_normalize
from legal_dataset.inventory import PROFILES,parse_page,remember,filter_urls,boundary_urls,import_partitions
from legal_dataset.scheduling import HostLimiter,allowed_delay
from legal_dataset.resources import worker_count,check_disk,storage_estimate,DEFAULTS
from legal_dataset.structure import table_geometry,page_views,paragraph_spans
from legal_dataset.analysis_tools import agreement,glossary,resolve_citations,risk_screen
from legal_dataset.similarity import candidates,calibration,overlap_audit
from legal_dataset.maintenance import backup,restore,migrate,retention_plan,purge
from legal_dataset.legal import graph_errors,skeleton
from legal_dataset.release import export,check_release
from legal_dataset.ocr import preprocess


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=Store(Path(self.temp.name)/'state')
        self.settings,_=load_config();self.s=fixtures.source(True);self.sources={self.s.source_id:self.s};self.store.settings=self.settings
    def tearDown(self):self.store.close();self.temp.cleanup()
    def make_doc(self,*a,**kw):return fixtures.PipelineTests.make_doc(self,*a,**kw)
    def eligible(self,d):return fixtures.PipelineTests.eligible(self,d)

    def test_host_reservations_are_atomic_across_connections(self):
        path=Path(self.temp.name)/'shared.sqlite'
        def reserve(_):
            limiter=HostLimiter(path)
            try:return limiter.reserve('fixture.example',2,100)
            finally:limiter.close()
        with ThreadPoolExecutor(max_workers=4) as pool:waits=list(pool.map(reserve,range(4)))
        self.assertEqual(sorted(waits),[0,2,4,6])

    def test_host_concurrency_lock_is_shared_across_workers(self):
        path=Path(self.temp.name)/'serial.sqlite';active=[0,0];mutex=threading.Lock()
        def call(_):
            limiter=HostLimiter(path)
            try:
                with limiter.serial('fixture.example'):
                    with mutex:active[0]+=1;active[1]=max(active)
                    time.sleep(.01)
                    with mutex:active[0]-=1
            finally:limiter.close()
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(call,range(4)))
        self.assertEqual(active[1],1)

    def test_slow_host_increases_delay(self):
        limiter=HostLimiter(Path(self.temp.name)/'slow.sqlite')
        try:
            limiter.reserve('fixture.example',2,100);limiter.observe('fixture.example',8,5)
            self.assertEqual(limiter.db.execute('SELECT delay FROM budgets').fetchone()[0],16)
        finally:limiter.close()

    def test_windows_half_open_and_weekdays(self):
        windows=[dict(start='09:00',end='10:00',weekdays=[0])]
        self.assertEqual(allowed_delay(windows,datetime(2026,12,28,9,0,tzinfo=timezone.utc)),0)
        self.assertGreater(allowed_delay(windows,datetime(2026,12,28,10,0,tzinfo=timezone.utc)),0)

    def test_configuration_rejects_unsafe_new_options(self):
        for key,value in [('shard_segments',0),('extraction_workers',8),('languages',['xx']),('max_log_events',1)]:
            obj=json.loads(DEFAULT_CONFIG.read_text());obj['settings'][key]=value;p=Path(self.temp.name)/'bad.json';p.write_text(json.dumps(obj))
            with self.subTest(key=key),self.assertRaises(ValueError):load_config(p)

    def test_workers_respect_all_resource_caps(self):
        with patch('legal_dataset.resources.summary',return_value=dict(cpu_count=2,memory_capacity_bytes=16*1024**3,free_disk_bytes=16*1024**3)):
            self.assertEqual(worker_count(self.store.root,self.settings,4),2)
        with patch('legal_dataset.resources.summary',return_value=dict(cpu_count=8,memory_capacity_bytes=None,free_disk_bytes=16*1024**3)):
            self.assertEqual(worker_count(self.store.root,self.settings,4),1)
        with patch('legal_dataset.resources.summary',return_value=dict(cpu_count=8,memory_capacity_bytes=16*1024**3,free_disk_bytes=1)),self.assertRaises(ValueError):
            worker_count(self.store.root,self.settings,4)

    def test_parallel_extraction_commits_only_in_parent(self):
        for path in ('one','two'):self.store.add_artifact(self.s.source_id,'https://fixture.example/'+path,fixtures.HTML,'text/html','synthetic_fixture')
        with patch('legal_dataset.resources.worker_count',return_value=2):
            self.assertEqual(run_extract(self.store,self.sources,workers=2),2)
        self.assertEqual(len(list(self.store.documents())),2);self.assertTrue(self.store.audit()['valid'])

    def test_each_publication_adapter_has_visible_controls(self):
        documents={'bdlaws':'act-print-12.html','bdcode':'volume-1.pdf','supreme':'resources/documents/judgment.pdf',
                   'scob':'scob-1.pdf','subordinate':'decision-1.pdf',
                   **{k:'document.pdf' for k in ('gazette','ministry','directory','tribunal','statistics','status')}}
        from dataclasses import replace
        for adapter,href in documents.items():
            s=replace(self.s,adapter=adapter)
            page=parse_page(f'<main><a href="/{href}">Published</a><a href="?page=2" rel="next">Next</a><p>Total results: 12</p></main>'.encode(),s,s.seeds[0])
            with self.subTest(adapter=adapter):
                self.assertEqual(len(page['links']),1);self.assertEqual(len(page['next_pages']),1);self.assertEqual(page['total_count'],12)

    def test_untrusted_page_cannot_self_verify_year(self):
        page=parse_page(b'<a href="/act-1.html" data-publication-year="2020" data-metadata-verified="true">law</a>',self.s,self.s.seeds[0])
        self.assertEqual(page['links'][0]['year'],2020);self.assertFalse(page['links'][0]['metadata_verified'])

    def test_form_filters_use_reviewed_visible_exact_options(self):
        from dataclasses import replace
        raw=b'<form action="/index" method="get"><select name="year"><option value="2020">2020</option></select><select name="kind"><option value="civil">Civil</option></select></form>'
        profile=dict(reviewed=True,evidence='synthetic fixture',action='https://fixture.example/index',year_field='year',category_field='kind')
        s=replace(self.s,listing_profile=profile);page=parse_page(raw,s,s.seeds[0])
        self.assertEqual(filter_urls(page,s,2020,'civil'),['https://fixture.example/index?year=2020&kind=civil'])
        self.assertEqual(filter_urls(page,s,2021,'civil'),[])
        self.assertEqual(filter_urls(page,self.s,2020,'civil'),[])

    def test_missing_inventory_total_stays_null(self):
        page=parse_page(b'<main>No total is published</main>',self.s,self.s.seeds[0]);self.assertIsNone(page['total_count'])

    def test_template_history_and_boundary_rechecks(self):
        a=parse_page(b'<main><a href="/act-1.html">one</a></main>',self.s,self.s.seeds[0]);remember(self.store,self.s,self.s.seeds[0],a)
        b=parse_page(b'<article><a href="/act-2.html">two</a></article>',self.s,self.s.seeds[0]);result=remember(self.store,self.s,self.s.seeds[0],b)
        self.assertTrue(result['template_drift']);self.assertTrue(result['boundary_recheck'])
        self.assertEqual(boundary_urls(self.store,self.s.source_id),self.s.seeds)

    def test_partition_resume_by_year_and_category(self):
        self.store.enqueue(self.s,'https://fixture.example/a',year=2020,category='civil')
        self.store.enqueue(self.s,'https://fixture.example/b',year=2020,category='criminal')
        row=self.store.claim(year=2020,category='civil');self.assertEqual(row['url'],'https://fixture.example/a')
        self.assertIsNone(self.store.claim(year=2021))
        with self.assertRaises(ValueError):self.store.enqueue(self.s,'https://fixture.example/a',year=2021)

    def test_nested_lists_clause_offsets_and_footnote_parent(self):
        html=('<body><div class="lineremoves"><div class="txt-details">১. Parent\n(১) শর্ত প্রযোজ্য।\n(২) ব্যতিক্রম অক্ষত।'
              '<ol start="2"><li value="2">A<ul><li>B</li></ul></li></ol><span class="footnote" id="note-1" title="Source note">1</span></div></div></body>').encode()
        obj=extract_html(html,'bdlaws');s=obj['segments'][0]
        self.assertEqual(s['lists'][0]['start'],'2');self.assertEqual(s['lists'][0]['items'][0]['children'][0]['items'][0]['text'],'B')
        self.assertEqual(s['footnotes'][0]['parent_locator'],s['locator'])
        self.assertTrue(all(s['text'][c['start']:c['end']]==c['text'] for c in s['children']))

    def test_bilingual_dom_boundaries_do_not_infer_translations(self):
        o=extract_html('<main lang="bn"><p>বাংলা পাঠ।</p><section lang="en">English edition.</section></main>'.encode(),'bdlaws')
        self.assertEqual({x['language'] for x in o['language_manifestations']},{'bn','en'})
        self.assertTrue(all(x['translation_of'] is None for x in o['language_manifestations']))

    def test_merged_headers_remain_aligned_and_bad_spans_flagged(self):
        c=lambda t,h=False,rs='1',cs='1':dict(text=t,header=h,rowspan=rs,colspan=cs)
        g=table_geometry([[c('Group',True,cs='2')],[c('A',True),c('B',True)],[c('1'),c('2')]])
        self.assertEqual(g['column_header_paths']['r3c1'],['r1c1','r2c1']);self.assertFalse(g['flags'])
        self.assertIn('invalid_span',table_geometry([[c('bad',rs='-1')]])['flags'])
        self.assertIn('ragged_or_missing_cells',table_geometry([[c('a'),c('b')],[c('c')]])['flags'])

    def test_headers_kept_in_evidence_removed_only_from_corpus_view(self):
        pages=[dict(number=i,text=f'Official Header\nUnique page {i}.\nOfficial Footer') for i in range(1,5)]
        result=page_views(pages)
        self.assertIn('Official Header',result[0]['text']);self.assertNotIn('Official Header',result[0]['corpus_text'])

    def test_cross_page_spans_preserve_source_fragments(self):
        p=[dict(number=1,text='The condition shall not'),dict(number=2,text='apply unless the source says so.')]
        item=paragraph_spans(p)[0];self.assertEqual((item['page_start'],item['page_end']),(1,2))
        for f in item['fragments']:self.assertEqual(p[f['page']-1]['text'][f['start']:f['end']],f['text'])

    def test_ocr_geometric_transform_preserves_authoritative_original(self):
        from PIL import Image,ImageDraw
        original=Path(self.temp.name)/'original.png';processed=Path(self.temp.name)/'processed.png'
        image=Image.new('RGB',(160,100),'white');ImageDraw.Draw(image).rectangle((10,30,140,38),fill='black');image.save(original)
        before=digest(original.read_bytes());result=preprocess(original,processed,90,deskew=False)
        self.assertEqual(digest(original.read_bytes()),before);self.assertEqual(result['original_sha256'],before)
        with Image.open(processed) as p:self.assertEqual(p.size,(100,160))

    def test_citation_resolution_needs_date_reviewed_registry_and_unique_target(self):
        version=dict(entity_type='provision',provision_id='p',law_id='law',number='12',jurisdiction='BD',valid_from='2010-01-01',valid_to='2021-01-01',interval_verified=True,
                     review_status='accept',reviewer_category='qualified_legal',evidence=['synthetic'])
        doc=dict(canonical_legal_id='law',jurisdiction='BD',citation_candidates=[dict(citation_text='Section 12',target_id=None,scope='internal')])
        self.assertEqual(resolve_citations(doc,[version],[],'2020-01-01')[0]['target_id'],'p')
        self.assertIsNone(resolve_citations(doc,[version],[],None)[0]['target_id'])
        other=dict(version,provision_id='other')
        self.assertEqual(resolve_citations(doc,[version,other],[],'2020-01-01')[0]['resolution_status'],'ambiguous_versions')

    def test_historical_glossary_is_scoped_to_law_and_interval(self):
        term=dict(entity_type='term',term='term',law_id='law-a',definition='old',valid_from='2010-01-01',valid_to='2020-01-01',review_status='accept',reviewer_category='qualified_legal',evidence=['fixture'])
        newer=dict(term,definition='new',valid_from='2020-01-01',valid_to='2030-01-01')
        self.assertEqual(glossary([term,newer],'term','law-a','2020-01-01')['matches'][0]['definition'],'new')
        self.assertEqual(glossary([term],'term','law-b','2015-01-01')['status'],'not_found')

    def test_double_annotation_requires_independent_reviewers_and_threshold(self):
        a=[dict(id='x',reviewer_id='a',reviewer_category='qualified_legal',labels={'claim':'allegation'})]
        b=[dict(id='x',reviewer_id='b',reviewer_category='qualified_legal',labels={'claim':'finding'})]
        m=agreement(a,b,minimum_items=1);self.assertFalse(m['gold_ready']);self.assertEqual(m['fields']['claim']['exact_agreement'],0)
        with self.assertRaises(ValueError):agreement(a,a)
        self.assertFalse(agreement(a,[dict(b[0],labels=a[0]['labels'])])['gold_ready'])

    def test_similarity_fingerprints_and_calibration_are_inspectable(self):
        docs=[dict(id='a',text=fixtures.TEXT,split='train'),dict(id='b',text=fixtures.TEXT,split='test')]
        self.assertEqual(len(candidates(docs)),1);self.assertTrue(overlap_audit(docs)['near_duplicate_cross_split'])
        self.assertEqual(calibration([dict(a=fixtures.TEXT,b=fixtures.TEXT,duplicate=True)])['precision'],1)
        self.assertEqual(calibration([])['status'],'not_calibrated')

    def test_rare_attribute_combinations_get_review_not_anonymity_claim(self):
        r=risk_screen([dict(id='a',quasi_identifiers=dict(district='fixture',age_band='adult'))])
        self.assertEqual(r['risky_ids'],['a']);self.assertFalse(r['certifies_anonymity'])

    def test_mandatory_and_typed_legal_links(self):
        e=skeleton('provision');e.update(provision_id='p',review_status='accept',law_id=None)
        self.assertIn('mandatory_entity_field_missing',{x['rule'] for x in graph_errors([e],{})})
        c=skeleton('court');c['court_id']='court';e['law_id']='court'
        self.assertIn('wrong_reference_type',{x['rule'] for x in graph_errors([e,c],{})})

    def test_configurable_shards_and_incremental_diff(self):
        self.eligible(self.make_doc());self.store.settings['shard_segments']=1
        first=export(self.store,self.sources,'fixture-first');folder=Path(first['path'])
        self.assertTrue(check_release(folder)['valid'])
        self.assertEqual(len(json.loads((folder/'diff.json').read_text())['added']),1)
        second=export(self.store,self.sources,'fixture-second')
        diff=json.loads((Path(second['path'])/'diff.json').read_text());self.assertEqual(diff['added'],[]);self.assertEqual(diff['changed'],[])

    def test_incremental_release_accounts_for_all_record_transitions(self):
        # Distinct synthetic manifestations share one reviewed fixture group.
        docs=[self.eligible(self.make_doc(url='https://fixture.example/'+name))
              for name in ('changed','removed','retained')]
        self.assertEqual(len({d['id'] for d in docs}),3)
        self.store.settings['shard_segments']=1
        first=Path(export(self.store,self.sources,'transitions-first')['path'])
        original_manifest=(first/'manifest.json').read_bytes()
        changed,removed,retained=docs
        changed['modification_notice']='Synthetic metadata correction.'
        self.store.save_document(changed,'fixture_metadata_correction')
        removed['factual_verification']='pending'
        self.store.save_document(removed,'fixture_review_withdrawal')
        added=self.eligible(self.make_doc(url='https://fixture.example/added'))
        second=Path(export(self.store,self.sources,'transitions-second')['path'])
        diff=json.loads((second/'diff.json').read_text())
        self.assertEqual(diff['previous_release'],'transitions-first')
        self.assertEqual(diff['added'],[added['id']])
        self.assertEqual(diff['changed'],[changed['id']])
        self.assertEqual(diff['removed'],[removed['id']])
        self.assertEqual(diff['excluded'],[removed['id']])
        self.assertNotIn(retained['id'],diff['changed'])
        self.assertEqual((first/'manifest.json').read_bytes(),original_manifest)
        for folder in (first,second):
            self.assertTrue(check_release(folder)['valid'])
            manifest=json.loads((folder/'manifest.json').read_text())
            shards=[f for f in manifest['files'] if f['path'].startswith('pretraining-') and f['path'].endswith('.txt')]
            self.assertEqual(len(shards),manifest['chunks'])
            self.assertTrue(all(f['records']==1 for f in shards))

    def test_backup_reversible_migration_and_restore_preserve_data(self):
        self.make_doc();saved=backup(self.store)
        self.assertEqual(migrate(self.store,2)['to_schema'],2)
        self.assertEqual(len(list(self.store.documents())),1)
        self.assertEqual(migrate(self.store,1)['to_schema'],1)
        restore(self.store,saved['id']);self.assertEqual(len(list(self.store.documents())),1);self.assertTrue(self.store.audit()['valid'])

    def test_retention_removes_only_new_state_copies(self):
        d=self.make_doc();aid=d['artifact_id'];source=Path(self.temp.name)/'outside-original';source.write_text('preserved')
        plan=retention_plan(self.store,[aid],'prohibited_content');self.assertEqual(purge(self.store,plan['id'])['status'],'dry_run')
        result=purge(self.store,plan['id'],True);self.assertEqual(result['artifacts'],1);self.assertEqual(source.read_text(),'preserved')
        self.assertFalse(list(self.store.documents()));self.assertTrue(self.store.audit()['valid'])

    def test_retention_refuses_immutable_release_and_backup_references(self):
        d=self.make_doc();backup(self.store);plan=retention_plan(self.store,[d['artifact_id']],'retention_expired')
        self.assertIn('artifact_retained_in_backup',plan['blockers'])
        with self.assertRaises(ValueError):purge(self.store,plan['id'],True)

    def test_logs_are_bounded_and_performance_is_measured(self):
        self.store.settings['max_log_events']=100
        for _ in range(110):self.store.event('fixture','controlled')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM events').fetchone()[0],100)
        self.store.measure('fixture',2,.5)
        row=self.store.db.execute('SELECT items,elapsed_seconds FROM measurements').fetchone();self.assertEqual(tuple(row),(2,.5))

    def test_disk_budget_and_estimate_distinguish_peak_and_final(self):
        from collections import namedtuple
        Usage=namedtuple('Usage','total used free')
        with patch('legal_dataset.resources.shutil.disk_usage',return_value=Usage(10,9,1)),self.assertRaises(ValueError):check_disk(self.store.root,2)
        e=storage_estimate(1000,1,self.settings);self.assertGreater(e['estimated_peak_disk_bytes'],e['estimated_final_bytes'])

    def test_two_column_candidate_is_reviewable_without_losing_original(self):
        from legal_dataset.layout import order_columns
        text='Header\nLeft condition one          Right condition one\nLeft exception two          Right exception two\nLeft qualifier three        Right qualifier three\nFooter'
        result=order_columns(text)
        self.assertEqual(result['layout_text'],text)
        self.assertIn('two_column_candidate',result['reading_order'])
        self.assertLess(result['text'].index('Left qualifier'),result['text'].index('Right condition'))

    def test_unqualified_alias_or_non_exact_evidence_is_rejected(self):
        from legal_dataset.analysis_tools import validate_aliases
        d=self.make_doc();s=d['segments'][0]
        a=dict(alias='FIX',law_id='law',jurisdiction='BD',status='approved',reviewer_category='qualified_legal',confidence='high',
               evidence=[dict(document_id=d['id'],segment_id=s['id'],text='invented',start=0,end=8)],
               valid_from='2010-01-01',valid_to='2030-01-01',reviewed_at='2026-01-01',reviewer_id='synthetic')
        with self.assertRaises(ValueError):validate_aliases([a],{d['id']:d})

    def test_corpus_view_requires_its_own_revision_bound_review(self):
        from legal_dataset.quality import validate_document
        d=self.eligible(self.make_doc());d['segments'][0]['corpus_text']='changed corpus view'
        self.assertIn('corpus_view_review_required',validate_document(d,self.s,self.store))

    def test_invalid_robots_cannot_become_implicit_permission(self):
        from legal_dataset.acquire import Fetcher,FetchError
        with patch.object(Fetcher,'_pace'),self.assertRaises(FetchError):
            Fetcher(self.store,self.s,lambda *args:(200,{},b'CAPTCHA required')).get(self.s.seeds[0])

    def test_fractional_robots_delay_is_preserved(self):
        from legal_dataset.acquire import Fetcher
        with patch.object(Fetcher,'_pace'):
            parser,delay=Fetcher(self.store,self.s,lambda *args:(200,{},b'User-agent: *\nCrawl-delay: 12.5\nAllow: /\n'))._robots(self.s.seeds[0])
        self.assertEqual(delay,12.5)

    def test_visible_date_filters_preserve_published_bounds(self):
        from dataclasses import replace
        profile=dict(reviewed=True,evidence='fixture',action='https://fixture.example/index',year_field=None,category_field=None,date_start_field='from',date_end_field='to')
        s=replace(self.s,listing_profile=profile)
        page=parse_page(b'<form method="get" action="/index"><input name="from" type="date" min="2010-01-01"><input name="to" type="date" max="2026-12-24"></form>',s,s.seeds[0])
        self.assertEqual(filter_urls(page,s,date_start='2020-01-01',date_end='2020-12-31'),['https://fixture.example/index?from=2020-01-01&to=2020-12-31'])
        self.assertEqual(filter_urls(page,s,date_end='2027-01-01'),[])

    def test_no_default_internal_citation_mapping(self):
        version=dict(entity_type='provision',provision_id='p',law_id='law',number='12',jurisdiction='BD',valid_from='2010-01-01',valid_to='2021-01-01',interval_verified=True,
                     review_status='accept',reviewer_category='qualified_legal',evidence=['fixture'])
        doc=dict(canonical_legal_id='law',jurisdiction='BD',citation_candidates=[dict(citation_text='Section 12')])
        self.assertIsNone(resolve_citations(doc,[version],[],'2020-01-01')[0]['target_id'])

    def test_verified_category_can_refine_only_an_unknown_source_bucket(self):
        q=self.store.enqueue(self.s,self.s.seeds[0],category=self.s.source_type)
        self.store.enqueue(self.s,self.s.seeds[0],category='civil')
        self.assertEqual(self.store.db.execute('SELECT category FROM queue WHERE id=?',(q,)).fetchone()[0],'civil')
        with self.assertRaises(ValueError):self.store.enqueue(self.s,self.s.seeds[0],category='criminal')

    def test_resource_hold_cannot_be_cleared_by_a_legal_attestation(self):
        from legal_dataset.review import apply_reviews
        d=self.make_doc()
        r=dict(document_id=d['id'],revision_id=d['revision_id'],content_hash=d['content_hash'],reviewer_id='fixture',reviewer_category='qualified_legal',
               reviewed_at='2026-01-01',outcome='accept',evidence='fixture',fields=['editorial_status'],metadata={'resolved_quality_flags':['parser_memory_cap_unavailable_on_host']})
        with self.assertRaises(ValueError):apply_reviews(self.store,[r])

    def test_collected_template_drift_stays_blocked_through_extraction(self):
        from legal_dataset.acquire import Fetcher,collect
        q=self.store.enqueue(self.s,self.s.seeds[0],kind='listing');body=[fixtures.HTML]
        def transport(url,headers,limit):
            return (200,{},b'User-agent: *\nAllow: /\n') if url.endswith('robots.txt') else (200,{'content-type':'text/html'},body[0])
        with patch.object(Fetcher,'_pace'):
            collect(self.store,self.sources,self.settings,transport=transport)
            self.store.finish(q,'pending');body[0]=fixtures.HTML.replace(b'<main>',b'<main class="changed">')
            collect(self.store,self.sources,self.settings,transport=transport)
        row=self.store.db.execute('SELECT state,error FROM queue WHERE id=?',(q,)).fetchone()
        self.assertEqual(tuple(row),('blocked','template_drift_requires_adapter_review'))
        run_extract(self.store,self.sources)
        self.assertTrue(any('template_drift_requires_adapter_review' in d['quality_flags'] for d in self.store.documents()))

    def test_inventory_import_requires_real_link_and_exact_evidence(self):
        data=('<main><p>'+fixtures.TEXT+' Published 2020.</p><a href="https://unapproved.example/a.pdf">Other source</a><a href="/published.pdf">Published decision</a></main>').encode()
        d=self.make_doc(data)
        e=dict(source_id=self.s.source_id,url='https://fixture.example/published.pdf',publication_year=2020,category='civil',
               evidence_document_id=d['id'],evidence_text='Published 2020.',reviewer_category='qualified_legal',review_status='accept')
        self.assertEqual(import_partitions(self.store,self.sources,[e]),1)
        self.assertEqual(self.store.claim(year=2020,category='civil')['url'],e['url'])
        with self.assertRaises(ValueError):import_partitions(self.store,self.sources,[dict(e,evidence_text='invented year')])


if __name__=='__main__':unittest.main()
