"""Synthetic fixtures exercise security boundaries and actual end-to-end output."""
import copy
import json
import tempfile
import unittest
import contextlib
import io
import os
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from legal_dataset.acquire import FetchError, Fetcher, collect, retry_delay
from legal_dataset.extract import discover_links, extract_html, language, normalize, run_extract, run_normalize
from legal_dataset.legal import ENTITY_FIELDS, identity, run_annotate, run_link, skeleton, temporal_lookup, validate_entity
from legal_dataset.policy import DEFAULT_CONFIG, VERSION, Source, canonical_url, contained, digest, load_config, stable_id
from legal_dataset.quality import assign_splits, existing_indexes, privacy_safety, redact, validate_all, validate_document
from legal_dataset.release import check_release, export, rag_query
from legal_dataset.review import apply_reviews
from legal_dataset.storage import Store
from legal_dataset.legal import graph_errors, near_duplicates
from legal_dataset.minimize import minimize
from legal_dataset.ocr import confidence
from legal_dataset.prepare import abstention_probes, evaluate, prepare_qa

TEXT='এই পরীক্ষামূলক পাঠ কেবল কৃত্রিম fixture। এখানে কোনো বাস্তব আইন বা মামলা বর্ণনা করা হয়নি। শর্ত ও ব্যতিক্রম পুরো অংশের সঙ্গে থাকবে। No real legal rule is asserted. '
HTML=('<html><head><title>Synthetic fixture</title></head><body><nav>SECRET NAV</nav><main><h1>Fixture</h1><p>'+TEXT+
      '</p><p>Section 12(2) is a fictional reference.</p><table><tr><th colspan="2">Unit</th></tr><tr><td>১</td><td>২</td></tr></table></main></body></html>').encode()


def source(approved=False):
    raw=json.loads(DEFAULT_CONFIG.read_text())['sources'][0]
    raw.update(source_id='TEST-SOURCE',publisher='Synthetic fixture',seeds=['https://fixture.example/index'],hosts=['fixture.example'],adapter='bdlaws')
    if approved:
        raw['permission'].update(status='approved',evidence='synthetic-fixture-only',reviewed_at=str(date.today()),expires_at='2099-01-01',raw_retention=True)
        raw['rights'].update(status='approved',evidence='synthetic-fixture-only',reviewed_at=str(date.today()),expires_at='2099-01-01',license='test-only',attribution='Synthetic test',training=True,redistribution=True)
    return Source(**raw)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/'state')
        self.s=source(True)
        self.settings,self.sources=load_config()
        self.sources={self.s.source_id:self.s}

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def make_doc(self,text=HTML,url='https://fixture.example/document'):
        aid=self.store.add_artifact(self.s.source_id,url,text,'text/html','synthetic_fixture')
        run_extract(self.store,self.sources)
        run_normalize(self.store)
        return next(d for d in self.store.documents() if d['artifact_id']==aid)

    def eligible(self,d):
        review=dict(document_id=d['id'],revision_id=d['revision_id'],content_hash=d['content_hash'],reviewer_id='synthetic-reviewer',reviewer_category='qualified_legal',
                    reviewed_at=str(date.today()),outcome='accept',evidence='synthetic test attestation; not real expert review',
                    fields=['factual_verification','editorial_status','privacy_status','safety_status'],
                    metadata=dict(canonical_legal_id='SYNTHETIC-ONLY',document_type='law',split_group='SYNTHETIC-GROUP',grouping_review='approved'))
        apply_reviews(self.store,[review])
        document_id=d['id']
        d=next(item for item in self.store.documents() if item['id']==document_id)
        d['rights_status']='approved'
        self.store.save_document(d,'test')
        with self.store.db:
            self.store.db.execute("INSERT OR REPLACE INTO meta VALUES('inherited_index_ready','true')")
        assign_splits(self.store,self.settings)
        return next(item for item in self.store.documents() if item['id']==document_id)

    def test_exact_url_boundaries_and_meaningful_query(self):
        self.assertEqual(canonical_url('https://FIXTURE.example/a?page=2&court=1#top'),'https://fixture.example/a?page=2&court=1')
        for url in ['http://fixture.example/a','https://user:pass@fixture.example/a','https://fixture.example/%252e%252e/a','https://fixture.example/a?token=private']:
            with self.subTest(url=url),self.assertRaises(ValueError):canonical_url(url)
        with self.assertRaises(ValueError):self.s.allows('https://fixture.example.evil/a')

    def test_nonpublic_dns_rejected(self):
        from legal_dataset.policy import public_addresses
        with patch('socket.getaddrinfo',return_value=[(None,None,None,None,('127.0.0.1',443))]),self.assertRaises(ValueError):
            public_addresses('fixture.example')

    def test_malicious_local_path(self):
        for path in ('../escape','/etc/passwd','raw/../../bad'):
            with self.assertRaises(ValueError):contained(self.store.root,path)

    def test_config_limits_fail_before_network(self):
        obj=json.loads(DEFAULT_CONFIG.read_text());obj['sources'][0]['concurrency']=4
        p=Path(self.temp.name)/'config.json';p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError):load_config(p)

    def test_unknown_permission_never_calls_transport(self):
        s=source(False)
        with patch('legal_dataset.acquire.Fetcher._request') as request:
            with self.assertRaises(ValueError):Fetcher(self.store,s).get(s.seeds[0])
            request.assert_not_called()

    def test_expired_permission(self):
        s=source(True);s.permission['expires_at']='2000-01-01'
        with self.assertRaises(ValueError):s.require_permission()

    def test_robots_denial(self):
        calls=[]
        def transport(url,headers,limit):
            calls.append(url)
            return 200,{'content-type':'text/plain'},b'User-agent: *\nDisallow: /private\n'
        with patch.object(Fetcher,'_pace'):
            with self.assertRaisesRegex(FetchError,'robots_denied'):
                Fetcher(self.store,self.s,transport).get('https://fixture.example/private')
        self.assertEqual(calls,['https://fixture.example/robots.txt'])

    def test_robots_missing_fails_closed(self):
        with patch.object(Fetcher,'_pace'),self.assertRaisesRegex(FetchError,'robots_unavailable'):
            Fetcher(self.store,self.s,lambda *a:(404,{},b'')).get(self.s.seeds[0])

    def test_redirect_outside_policy_stops(self):
        def transport(url,headers,limit):
            return (200,{},b'User-agent: *\nAllow: /\n') if url.endswith('robots.txt') else (302,{'location':'https://unapproved.example/a'},b'')
        with patch.object(Fetcher,'_pace'),self.assertRaises(ValueError):
            Fetcher(self.store,self.s,transport).get(self.s.seeds[0])

    def test_pdf_signature(self):
        def transport(url,headers,limit):
            return (200,{},b'User-agent: *\nAllow: /\n') if url.endswith('robots.txt') else (200,{'content-type':'application/pdf'},b'<html>error</html>')
        with patch.object(Fetcher,'_pace'),self.assertRaisesRegex(FetchError,'pdf_signature_mismatch'):
            Fetcher(self.store,self.s,transport).get(self.s.seeds[0])

    def test_rate_limit_durable_retry(self):
        q=self.store.enqueue(self.s,self.s.seeds[0])
        def transport(url,headers,limit):
            return (200,{},b'User-agent: *\nAllow: /\n') if url.endswith('robots.txt') else (429,{'retry-after':'3600'},b'')
        with patch.object(Fetcher,'_pace'):
            collect(self.store,self.sources,self.settings,transport=transport)
        row=self.store.db.execute('SELECT * FROM queue WHERE id=?',(q,)).fetchone()
        self.assertEqual(row['state'],'pending');self.assertEqual(row['error'],'rate_limited');self.assertIsNotNone(row['not_before'])
        self.assertIsNone(self.store.claim())

    def test_shared_host_budget(self):
        with patch('legal_dataset.acquire.GLOBAL_BUDGET',self.store.root/'test-host-budget.sqlite'),patch('legal_dataset.acquire.time.time',return_value=100),patch('legal_dataset.acquire.time.sleep') as sleep:
            a=Fetcher(self.store,self.s);a._pace('fixture.example',3)
            b=Fetcher(self.store,self.s);b._pace('fixture.example',3)
            sleep.assert_called_once_with(3)

    def test_collection_and_conditional_request(self):
        q=self.store.enqueue(self.s,self.s.seeds[0])
        observed=[]
        def transport(url,headers,limit):
            if url.endswith('robots.txt'):return 200,{},b'User-agent: *\nAllow: /\n'
            observed.append(headers)
            if headers.get('If-None-Match'):return 304,{},b''
            return 200,{'content-type':'text/html','etag':'test-etag'},HTML
        with patch.object(Fetcher,'_pace'):
            collect(self.store,self.sources,self.settings,transport=transport)
            self.store.finish(q,'pending')
            collect(self.store,self.sources,self.settings,transport=transport)
        self.assertEqual(len(observed),2)
        self.assertEqual(observed[1]['If-None-Match'],'test-etag')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM artifacts').fetchone()[0],1)

    def test_queue_idempotency_and_expired_lease_recovery(self):
        q=self.store.enqueue(self.s,self.s.seeds[0]);self.assertEqual(q,self.store.enqueue(self.s,self.s.seeds[0]))
        first=self.store.claim();self.assertEqual(first['id'],q);self.assertIsNone(self.store.claim())
        with self.store.db:self.store.db.execute("UPDATE queue SET lease_until='2000-01-01'")
        self.assertEqual(self.store.recover(),1)
        self.assertEqual(self.store.claim()['id'],q)

    def test_live_lease_not_recovered(self):
        self.store.enqueue(self.s,self.s.seeds[0]);self.store.claim()
        self.assertEqual(self.store.recover(),0)

    def test_integrity_and_idempotent_reprocessing(self):
        d=self.make_doc();self.assertEqual(run_extract(self.store,self.sources),0)
        a=self.store.db.execute('SELECT * FROM artifacts').fetchone()
        (self.store.root/a['path']).write_bytes(b'corrupt')
        self.assertFalse(self.store.audit()['valid'])
        with self.assertRaises(ValueError):run_extract(self.store,self.sources)

    def test_html_structure_notes_table_no_navigation(self):
        data=extract_html(HTML,'bdlaws')
        self.assertNotIn('SECRET NAV',data['text']);self.assertEqual(data['tables'][0]['rows'][0][0]['colspan'],'2')
        self.assertIn(TEXT.strip(),data['text'])
        b=b'<body><div class="lineremoves"><div class="txt-head">Title</div><div class="txt-details">1. Rule<span class="footnote" title="amended">2</span> exception</div></div></body>'
        self.assertEqual(extract_html(b,'bdlaws')['notes'][0]['text'],'amended')

    def test_unicode_digits_joiners_and_negation(self):
        text='বাংলা ১২৩\u200c\u200d\n  shall not  apply\r\n'
        self.assertEqual(normalize(text),'বাংলা ১২৩\u200c\u200d\nshall not apply')
        self.assertEqual(language('বাংলা ভাষা'),'bn')

    def test_citation_candidate_does_not_resolve_or_infer(self):
        self.make_doc();self.assertEqual(run_link(self.store),1)
        d=list(self.store.documents())[0];self.assertIsNone(d['citation_candidates'][0]['target_id'])
        self.assertEqual(d['legal_domains'],['unknown'])

    def test_null_scaffold_no_guilt_inference(self):
        self.make_doc();run_annotate(self.store)
        a=json.loads(self.store.db.execute('SELECT data FROM annotations').fetchone()[0])
        self.assertIsNone(a['findings']);self.assertIsNone(a['disposition']);self.assertIsNone(a['allegations'])

    def test_exact_evidence_and_allegation_attribution(self):
        d=self.make_doc();seg=d['segments'][0]
        e=skeleton('claim');e.update(claim_id='test-claim',claim_type='allegation',text=seg['text'],speaker_role='petitioner',
                                    evidence=[dict(document_id=d['id'],segment_id=seg['id'],text=seg['text'][:10],start=0,end=10)])
        self.assertTrue(validate_entity(e,{d['id']:d}))
        e['evidence'][0]['text']='invented'
        with self.assertRaises(ValueError):validate_entity(e,{d['id']:d})
        e['evidence'][0]['text']=seg['text'][:10];e['speaker_role']=None
        with self.assertRaises(ValueError):validate_entity(e,{d['id']:d})

    def test_automated_holding_rejected(self):
        d=self.make_doc();seg=d['segments'][0]
        e=skeleton('claim');e.update(claim_type='holding',evidence=[dict(document_id=d['id'],segment_id=seg['id'],text=seg['text'][:10],start=0,end=10)])
        with self.assertRaisesRegex(ValueError,'expert_review_required'):validate_entity(e,{d['id']:d})

    def test_temporal_day_boundaries_and_unknown_intervals(self):
        a=dict(provision_id='p',jurisdiction='BD',interval_verified=True,valid_from='2010-01-01',valid_to='2020-01-01',evidence=['fixture'])
        b=dict(a,valid_from='2020-01-01',valid_to=None,open_ended_verified=True)
        self.assertEqual(temporal_lookup([a,b],'2019-12-31','BD','p')['matches'],[a])
        for day in ('2020-01-01','2020-01-02'):
            self.assertEqual(temporal_lookup([a,b],day,'BD','p')['matches'],[b])
        b['open_ended_verified']=False
        self.assertEqual(temporal_lookup([b],'2021-01-01','BD','p')['status'],'insufficient_evidence')

    def test_identity_uses_court_and_decision_separately(self):
        self.assertNotEqual(identity('case','court-a','12/2020'),identity('case','court-b','12/2020'))
        self.assertNotEqual(identity('decision','court-a','12/2020','order-1'),identity('decision','court-a','12/2020','order-2'))
        self.assertIsNone(identity('case',None,'party name'))

    def test_privacy_bengali_digits_and_case_local_redaction(self):
        self.assertTrue(privacy_safety('যোগাযোগ: ০১৭১২৩৪৫৬৭৮'))
        x,c=redact('A private person',[dict(start=2,end=9,category='private_name',role='PARTY')],'case-1')
        self.assertNotIn('private',x);self.assertEqual(c,{'private_name':1})
        self.assertNotEqual(x,redact('A private person',[dict(start=2,end=9,category='private_name',role='PARTY')],'case-2')[0])

    def test_quarantine_and_no_unapproved_release(self):
        self.make_doc()
        r=export(self.store,self.sources,'test-release')
        self.assertEqual(r['status'],'blocked')
        self.assertFalse((self.store.root/'releases/test-release').exists())
        self.assertNotIn(TEXT,(self.store.root/'quarantine/reasons.jsonl').read_text())

    def test_revision_bound_human_review_required(self):
        d=self.make_doc();d.update(factual_verification='approved',editorial_status='approved',privacy_status='approved',safety_status='approved',excluded_from_training=False)
        errors=validate_document(d,self.s,self.store)
        self.assertIn('factual_verification_pending',errors)

    def test_inherited_split_preserved(self):
        d=self.make_doc();d.update(split_group='original-source',inherited_split='test')
        self.store.save_document(d,'test')
        with self.store.db:self.store.db.execute("INSERT OR REPLACE INTO meta VALUES('inherited_index_ready','true')")
        assign_splits(self.store,self.settings)
        self.assertEqual(list(self.store.documents())[0]['split'],'test')

    def test_heldout_exclusion_overrides_self_clearance(self):
        d=self.eligible(self.make_doc())
        with self.store.db:self.store.db.execute('INSERT INTO heldout VALUES(?,?)',('source_url',d['source_url']))
        self.assertIn('heldout_overlap',validate_document(d,self.s,self.store))

    def test_end_to_end_approved_synthetic_release_rag_and_integrity(self):
        d=self.eligible(self.make_doc())
        self.assertEqual(validate_document(d,self.s,self.store),[])
        result=export(self.store,self.sources,'fixture-v1')
        self.assertEqual(result['status'],'created')
        path=Path(result['path']);self.assertTrue(check_release(path)['valid'])
        self.assertEqual(rag_query(path,'পরীক্ষামূলক')['status'],'found')
        self.assertEqual(rag_query(path,'পরীক্ষামূলক',as_of='2020-01-01')['status'],'insufficient_evidence')
        self.assertEqual(export(self.store,self.sources,'fixture-v1')['status'],'existing_immutable_release')
        (path/'rag.jsonl').write_text('corrupt')
        self.assertFalse(check_release(path)['valid'])
        with self.assertRaises(ValueError):rag_query(path,'test')

    def test_cross_split_exact_leak_blocks_export(self):
        d=self.make_doc();d['split']='train';d['split_group']='a';self.store.save_document(d,'test')
        e=self.make_doc(url='https://fixture.example/other');e['split']='test';e['split_group']='b';self.store.save_document(e,'test')
        with self.assertRaisesRegex(ValueError,'integrity_or_split_failure'):export(self.store,self.sources,'bad-v1')

    def test_event_log_contains_no_raw_values(self):
        self.make_doc();run_annotate(self.store)
        events=[dict(r) for r in self.store.db.execute('SELECT * FROM events')]
        self.assertNotIn(TEXT,json.dumps(events));self.assertNotIn('https:',json.dumps(events))

    def test_template_drift_and_ocr_require_review(self):
        obj=extract_html(b'<body><div>new template</div></body>','bdlaws')
        self.assertIn('generic_template_requires_review',obj['quality_flags'])
        self.assertIn('short_text',obj['quality_flags'])

    def test_all_adapter_fixtures_preserve_context(self):
        for adapter in ('bdlaws','bdcode','gazette','supreme','scob','subordinate','ministry','directory','tribunal','statistics','status'):
            with self.subTest(adapter=adapter):
                obj=extract_html(HTML,adapter)
                self.assertIn(TEXT.strip(),obj['text'])
                self.assertNotIn('SECRET NAV',obj['text'])

    def test_visible_pagination_query_and_loop(self):
        listing=dict(links=[dict(href='?page=2&court=3',label='Next',rel='next'),dict(href='?page=2&court=3',label='Next',rel='next'),dict(href='https://evil.example/a.pdf',label='PDF',rel=None)])
        rows=discover_links(self.s,listing,'https://fixture.example/index')
        self.assertEqual(len(rows),1);self.assertIn('page=2&court=3',rows[0]['url'])
        self.assertEqual(rows[0]['kind'],'listing')

    def test_ocr_confidence_weights_and_missing_words(self):
        tsv='conf\ttext\n90\tবাংলা\n50\tAB\n-1\t\n'
        self.assertAlmostEqual(confidence(tsv),(90*5+50*2)/7)
        self.assertIsNone(confidence('conf\ttext\n-1\t\n'))

    def test_graph_missing_reference_and_parent_cycle(self):
        a=skeleton('provision');a.update(provision_id='p1',parent_provision_id='p2')
        b=skeleton('provision');b.update(provision_id='p2',parent_provision_id='p1')
        self.assertIn('entity_parent_cycle',{x['rule'] for x in graph_errors([a,b],{})})
        a['parent_provision_id']='missing'
        self.assertIn('unresolved_reference',{x['rule'] for x in graph_errors([a],{})})

    def test_redaction_invalidates_reviews_and_survives_normalize(self):
        d=self.eligible(self.make_doc())
        seg=d['segments'][0];start=seg['text'].index('কৃত্রিম')
        minimize(self.store,[dict(document_id=d['id'],revision_id=d['revision_id'],content_hash=d['content_hash'],case_scope='case-only',
                                 segments=[dict(segment_id=seg['id'],spans=[dict(start=start,end=start+7,category='private_name',role='PARTY')])])])
        d=list(self.store.documents())[0]
        self.assertTrue(d['excluded_from_training']);self.assertEqual(d['privacy_status'],'pending')
        run_normalize(self.store);d=list(self.store.documents())[0]
        self.assertIn('[PARTY-',d['text'])
        self.assertIn('privacy_status_pending',validate_document(d,self.s,self.store))

    def test_attestation_invalid_after_text_change(self):
        d=self.eligible(self.make_doc());d['text']+=' altered';d['content_hash']=digest(d['text'])
        self.assertIn('factual_verification_pending',validate_document(d,self.s,self.store))

    def test_evaluation_coverage_and_abstention_metrics(self):
        gold=[dict(id='x',abstain=True,claim_type='allegation'),dict(id='y',abstain=False)]
        preds=[dict(id='x',abstain=True,claim_type='judicial_finding'),dict(id='y',abstain=True)]
        m=evaluate(preds,gold);self.assertEqual(m['abstention_precision'],.5)
        self.assertEqual(m['metrics']['claim_type']['accuracy'],0)
        with self.assertRaises(ValueError):evaluate(preds[:1],gold)
        probes=abstention_probes();self.assertEqual(len(probes),8)
        self.assertTrue(all(x['excluded_from_training'] and x['synthetic'] for x in probes))

    def test_near_duplicates_review_only_and_revision_preserved(self):
        a=self.make_doc();b=self.make_doc(url='https://fixture.example/new')
        pairs=near_duplicates([a,b]);self.assertEqual(len(pairs),1);self.assertFalse(pairs[0]['merged'])
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM documents').fetchone()[0],2)

    def test_schema_type_failure_not_semantic_verification(self):
        d=self.make_doc();d['quality_flags']='valid'
        self.assertEqual(validate_document(d,self.s,self.store),['document_json_schema_failed'])

    def test_immutable_transformation_history(self):
        d=self.make_doc();before=self.store.db.execute('SELECT count(*) FROM document_history').fetchone()[0]
        d['editorial_status']='pending';self.store.save_document(d,'review-candidate')
        self.assertGreaterEqual(self.store.db.execute('SELECT count(*) FROM document_history').fetchone()[0],before)
        self.assertGreater(before,0)

    def test_qa_requires_eligible_source_and_keeps_all_conditions(self):
        body=('<body><div class="lineremoves"><div class="txt-head">Fixture</div><div class="txt-details">১. '+TEXT+'</div></div></body>').encode()
        d=self.make_doc(body)
        self.assertEqual(prepare_qa(self.store,self.sources)['candidates'],0)
        d=self.eligible(d)
        self.assertEqual(prepare_qa(self.store,self.sources)['candidates'],1)
        qa=json.loads((self.store.root/'staging/qa_candidates.jsonl').read_text())
        self.assertEqual(qa['answer'],d['segments'][0]['text'])
        self.assertTrue(qa['excluded_from_training'])

    def test_private_review_metadata_cannot_leak_export(self):
        d=self.eligible(self.make_doc());d['reviews']['privacy_status']['evidence']='private@example.com'
        self.store.save_document(d,'test')
        with self.assertRaisesRegex(ValueError,'export_metadata_or_text_privacy_safety_failure'):
            export(self.store,self.sources,'unsafe-metadata')

    def test_operator_pause_does_not_claim_items(self):
        self.store.enqueue(self.s,self.s.seeds[0]);(self.store.root/'PAUSE').touch()
        self.assertEqual(collect(self.store,self.sources,self.settings),0)
        self.assertEqual(self.store.db.execute('SELECT state FROM queue').fetchone()[0],'pending')

    def test_two_writers_cannot_mutate_same_state(self):
        other=Store(self.store.root)
        try:
            with self.store.lock(),self.assertRaisesRegex(ValueError,'another_pipeline_writer_active'):
                with other.lock():pass
        finally:other.close()

    def test_date_configuration_and_environment_precedence(self):
        with patch.dict(os.environ,{'BANGLABOT_LEGAL_CASE_START':'2011-01-01'}):
            settings,_=load_config();self.assertEqual(settings['case_start'],'2011-01-01')
        with patch.dict(os.environ,{'BANGLABOT_LEGAL_CASE_START':'2028-01-01'}),self.assertRaises(ValueError):load_config()

    def test_captcha_stops_without_bypass(self):
        def transport(url,headers,limit):
            return (200,{},b'User-agent: *\nAllow: /\n') if url.endswith('robots.txt') else (200,{'content-type':'text/html'},b'<html>CAPTCHA verification</html>')
        with patch.object(Fetcher,'_pace'),self.assertRaisesRegex(FetchError,'login_or_captcha'):
            Fetcher(self.store,self.s,transport).get(self.s.seeds[0])

    def test_private_storage_modes(self):
        self.make_doc();a=self.store.db.execute('SELECT path FROM artifacts').fetchone()[0]
        self.assertEqual(self.store.root.stat().st_mode & 0o777,0o700)
        self.assertEqual((self.store.root/a).stat().st_mode & 0o777,0o600)
        self.assertEqual((self.store.root/'state.sqlite').stat().st_mode & 0o777,0o600)

    def test_cli_contract_and_expected_blocking_exit_codes(self):
        from legal_dataset.__main__ import main
        state=Path(self.temp.name)/'cli'
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['--state',str(state),'doctor']),0)
            self.assertEqual(main(['--state',str(state),'discover']),0)
            self.assertEqual(main(['--state',str(state),'collect']),0)
            self.assertEqual(main(['--state',str(state),'validate','--strict']),2)
            self.assertEqual(main(['--state',str(state),'export','--version','blocked-v1']),2)

    def test_structured_conflict_is_not_automatically_resolved(self):
        from legal_dataset.conflicts import detect
        a=skeleton('law');a.update(law_id='same-law',official_number='1')
        b=skeleton('law');b.update(law_id='same-law',official_number='2')
        result=detect([a,b],[])
        self.assertEqual(result[0]['conflict_type'],'conflicting_official_number')
        self.assertEqual(result[0]['resolution_status'],'open');self.assertIsNone(result[0]['resolution'])

    def test_conflicting_inherited_groups_never_choose_last_split(self):
        root=Path(self.temp.name)/'old-project';(root/'corpus').mkdir(parents=True);(root/'evaluation').mkdir()
        (root/'corpus/old.jsonl').write_text(json.dumps(dict(split_group='ambiguous',split='train'))+'\n')
        (root/'evaluation/old.jsonl').write_text(json.dumps(dict(split_group='ambiguous',split='test'))+'\n')
        result=existing_indexes(self.store,root)
        self.assertEqual(len(result['conflicts']),1)
        self.assertIsNone(self.store.db.execute("SELECT split FROM splits WHERE group_id='ambiguous'").fetchone())

    def test_every_entity_scaffold_has_independent_review_gate(self):
        for kind in ENTITY_FIELDS:
            e=skeleton(kind)
            self.assertEqual(e['review_status'],'pending')
            self.assertTrue(e['excluded_from_training'])


if __name__=='__main__':
    unittest.main()
