"""Independent negative acceptance cases; no real legal facts or human approvals."""
import copy
import io
import json
import subprocess
import sys
import unittest
from dataclasses import replace

from legal_dataset.tests import test_continuation as continuation
from legal_dataset.tests import test_pipeline as fixtures
from legal_dataset.legal import graph_errors,skeleton,run_annotate
from legal_dataset.quality import validate_all
from legal_dataset.quality import validate_document
from legal_dataset.release import export
from legal_dataset.schema import valid
from legal_dataset.handoff import review_queue
from legal_dataset.review import apply_reviews
from datetime import date
from unittest.mock import patch,MagicMock
from legal_dataset.acquire import Fetcher,FetchError,AGENT
from legal_dataset.report import report
from legal_dataset.legal import identity
from legal_dataset.extract import run_extract,run_normalize
from legal_dataset.legal import run_link


class AcceptanceControls(unittest.TestCase):
    setUp=continuation.ContinuationTests.setUp
    tearDown=continuation.ContinuationTests.tearDown
    make_doc=continuation.ContinuationTests.make_doc
    eligible=continuation.ContinuationTests.eligible

    def claim(self,d):
        seg=d['segments'][0]
        e=skeleton('claim')
        e.update(claim_id='synthetic-claim',claim_type='allegation',speaker_role='petitioner',text=seg['text'],
                 reviewer_category='qualified_legal',review_status='accept',
                 evidence=[dict(document_id=d['id'],segment_id=seg['id'],text=seg['text'],start=0,end=len(seg['text']))])
        return e

    def test_invalid_accepted_annotation_blocks_export_before_any_files(self):
        d=self.eligible(self.make_doc());e=self.claim(d)
        run_annotate(self.store,entities=[e])
        e['evidence'][0]['text']='unsupported synthetic quote'
        with self.store.db:self.store.db.execute('UPDATE annotations SET data=?',(json.dumps(e),))
        result=validate_all(self.store,self.sources)
        self.assertEqual(len(result['invalid_annotation_ids']),1)
        self.assertFalse(result['release_ready'])
        with self.assertRaisesRegex(ValueError,'annotation_validation_failure'):
            export(self.store,self.sources,'must-not-exist')
        self.assertFalse(list((self.store.root/'releases').iterdir()))

    def test_pending_invalid_annotation_also_cannot_bypass_failure(self):
        d=self.eligible(self.make_doc());e=self.claim(d);e['review_status']='pending'
        e['evidence'][0]['end']+=100
        with self.store.db:self.store.db.execute('INSERT INTO annotations VALUES(?,?,?)',('bad',d['id'],json.dumps(e)))
        with self.assertRaisesRegex(ValueError,'annotation_validation_failure'):
            export(self.store,self.sources,'pending-invalid')

    def test_disabled_source_cannot_export_previously_approved_records(self):
        self.eligible(self.make_doc())
        disabled=replace(self.s,enabled=False)
        self.assertFalse(disabled.export_allowed())
        r=export(self.store,{disabled.source_id:disabled},'disabled-source')
        self.assertEqual(r['status'],'blocked')
        self.assertFalse(list((self.store.root/'releases').iterdir()))

    def test_bangla_and_english_can_coexist_without_translation(self):
        bn='এটি কেবল কৃত্রিম পরীক্ষার পাঠ। কোনো বাস্তব আইন বা মামলার কথা বলা হচ্ছে না। '
        en='This is synthetic test material only and describes no real law or case. '
        docs=[]
        for lang,text in [('bn',bn),('en',en)]:
            raw=('<html><body><main><p>'+text*4+'</p></main></body></html>').encode()
            docs.append(self.eligible(self.make_doc(raw,url='https://fixture.example/'+lang)))
        self.assertEqual({d['language'] for d in docs},{'bn','en'})
        result=export(self.store,self.sources,'bilingual-fixture')
        from pathlib import Path
        rows=[json.loads(x) for x in (Path(result['path'])/'laws.jsonl').read_text().splitlines()]
        self.assertEqual({r['language']:r['text'] for r in rows},{d['language']:d['text'] for d in docs})
        chunks=[json.loads(x) for x in (Path(result['path'])/'rag.jsonl').read_text().splitlines()]
        by_id={d['id']:d for d in docs}
        for c in chunks:
            d=by_id[c['document_id']]
            self.assertEqual(c['source_url'],d['source_url']);self.assertEqual(c['parent_context'],d['id'])
            self.assertEqual(c['text'],next(s['text'] for s in d['segments'] if s['id']==c['chunk_id']))
            self.assertTrue(c['locator'])

    def test_request_enforces_declared_length_stream_limit_and_truncation(self):
        for data,declared,limit,code in [(b'abc','6',8,'truncated_response'),(b'abc','99',8,'file_size_or_length_invalid'),
                                         (b'0123456789',None,8,'file_size_limit')]:
            with self.subTest(code=code):
                payload=io.BytesIO(data);response=MagicMock(status=200)
                response.getheaders.return_value=[('content-type','text/plain')]+([('content-length',declared)] if declared else [])
                response.read.side_effect=payload.read
                connection=MagicMock();connection.getresponse.return_value=response
                with patch('legal_dataset.acquire.public_addresses',return_value=['1.1.1.1']),patch('legal_dataset.acquire.PinnedHTTPS',return_value=connection):
                    with self.assertRaisesRegex(FetchError,code):Fetcher(self.store,self.s)._request(self.s.seeds[0],{},limit)
                connection.close.assert_called_once()

    def test_project_user_agent_is_transparent_on_every_request(self):
        seen=[]
        def transport(url,headers,limit):
            seen.append(headers)
            return (200,{},b'User-agent: *\nAllow: /\n') if url.endswith('robots.txt') else (200,{'content-type':'text/plain'},b'Synthetic test')
        with patch.object(Fetcher,'_pace'):Fetcher(self.store,self.s,transport).get(self.s.seeds[0])
        self.assertEqual(len(seen),2)
        self.assertTrue(all(h['User-Agent']==AGENT and h['Accept-Encoding']=='identity' for h in seen))
        self.assertIn('BanglaBot',AGENT)

    def test_year_coverage_tracks_future_unknown_and_preserves_older_scope(self):
        report(self.store,self.sources,self.settings)
        coverage=json.loads((self.store.root/'reports/year_coverage.json').read_text())
        self.assertEqual([r['year'] for r in coverage],list(range(2010,2028)))
        for r in coverage:
            self.assertIsNone(r['published_inventory']);self.assertEqual(r['parsed_decisions'],0)
            self.assertEqual(r['coverage'],'future_pending' if r['year']>date.today().year else 'unknown')
        self.assertTrue(self.settings['include_older_laws'])

    def test_legal_identity_separates_authority_type_and_decision(self):
        keys=[identity('law','authority-a','1'),identity('law','authority-b','1'),identity('ordinance','authority-a','1'),
              identity('decision','court-a','1','order-a'),identity('decision','court-a','1','order-b')]
        self.assertEqual(len(set(keys)),5)
        self.assertIsNone(identity('law',None,'1'))
        self.assertEqual(identity('law','authority-a','1'),keys[0])

    def test_processing_stages_repeat_without_fetching_or_inflating_counts(self):
        d=self.make_doc()
        with patch('socket.create_connection') as network:
            for _ in range(2):
                self.assertEqual(run_extract(self.store,self.sources),0)
                self.assertEqual(run_normalize(self.store),1)
                run_link(self.store);run_annotate(self.store)
                validate_all(self.store,self.sources)
                self.assertEqual(export(self.store,self.sources,'stage-fixture')['status'],'blocked')
            network.assert_not_called()
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0],1)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM documents').fetchone()[0],1)
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM annotations').fetchone()[0],1)
        self.assertEqual(next(self.store.documents())['id'],d['id'])

    def test_changed_bytes_create_revision_without_erasing_previous_manifestation(self):
        first=self.make_doc()
        second=self.make_doc(fixtures.HTML.replace(b'Synthetic fixture',b'Changed synthetic fixture'))
        self.assertEqual(first['manifestation_id'],second['manifestation_id'])
        self.assertNotEqual(first['revision_id'],second['revision_id'])
        self.assertNotEqual(first['artifact_id'],second['artifact_id'])
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM artifacts').fetchone()[0],2)
        self.assertEqual(len(list(self.store.documents())),2)
        self.assertTrue(self.store.audit()['valid'])

    def test_artifact_lineage_links_and_invalid_parents_are_audited(self):
        root=self.store.add_artifact(self.s.source_id,'https://fixture.example/original',b'original','text/plain','synthetic_fixture')
        child=self.store.add_artifact(self.s.source_id,'https://fixture.example/child',b'derivative','text/plain','synthetic_fixture',parent=root)
        self.assertTrue(self.store.audit()['valid'])
        with self.store.db:self.store.db.execute('UPDATE artifacts SET parent_id=? WHERE id=?',(child,root))
        self.assertFalse(self.store.audit()['valid'])

    def test_invalid_annotation_batch_has_no_partial_commit(self):
        d=self.make_doc();good=self.claim(d);bad=copy.deepcopy(good);bad['evidence'][0]['start']=999999
        with self.assertRaises(ValueError):run_annotate(self.store,entities=[good,bad])
        self.assertEqual(self.store.db.execute('SELECT COUNT(*) FROM annotations').fetchone()[0],0)

    def test_typed_entity_reference_cannot_be_a_document_or_segment(self):
        d=self.make_doc();e=skeleton('case');e['case_id']='synthetic-case'
        for target in (d['id'],d['segments'][0]['id']):
            with self.subTest(target=target):
                e['court_id']=target
                self.assertIn('wrong_reference_type',{x['rule'] for x in graph_errors([e],{d['id']:d})})

    def test_singular_and_plural_source_locators_enforce_reference_kind(self):
        d=self.make_doc();c=skeleton('court');c['court_id']='synthetic-court'
        for kind,field in [('provision','segment_id'),('decision','paragraph_ids'),('citation','source_document_id')]:
            e=skeleton(kind);id_field={'provision':'provision_id','decision':'decision_id','citation':'citation_id'}[kind]
            e[id_field]='synthetic-'+kind;e[field]=['synthetic-court'] if field.endswith('_ids') else 'synthetic-court'
            rules={x['rule'] for x in graph_errors([e,c],{d['id']:d})}
            self.assertIn('grounding_reference_not_document' if field=='source_document_id' else 'segment_reference_not_segment',rules)

    def test_plural_entity_links_enforce_target_type(self):
        court=skeleton('court');court['court_id']='synthetic-court'
        for kind,field in [('decision','provision_ids'),('decision','reasoning_claim_ids'),('case','joined_case_ids'),('provision','amendment_event_ids')]:
            with self.subTest(field=field):
                e=skeleton(kind);e[{'decision':'decision_id','case':'case_id','provision':'provision_id'}[kind]]='synthetic-'+kind
                e[field]=['synthetic-court']
                self.assertIn('wrong_reference_type',{x['rule'] for x in graph_errors([court,e],{})})

    def test_identifier_arrays_reject_objects_numbers_duplicates_and_empty_ids(self):
        d=self.make_doc();e=self.claim(d)
        for bad in ([{}],[1],[''],['same','same']):
            with self.subTest(value=bad):
                e['provision_ids']=bad;self.assertFalse(valid('claim',e))

    def test_selective_extraction_uses_verified_partition_year_without_guessing(self):
        artifact_ids=[]
        for name,year in [('known',2020),('other',2021),('unknown',None)]:
            url='https://fixture.example/'+name
            aid=self.store.add_artifact(self.s.source_id,url,fixtures.HTML,'text/html','synthetic_fixture')
            qid=self.store.enqueue(self.s,url,year=year)
            self.store.finish(qid,'completed',artifact_id=aid);artifact_ids.append(aid)
        self.assertEqual(run_extract(self.store,self.sources,year=2020),1)
        self.assertEqual([d['artifact_id'] for d in self.store.documents()],[artifact_ids[0]])
        self.assertEqual(run_extract(self.store,self.sources,year=2020),0)
        self.assertEqual(run_extract(self.store,self.sources,artifact_id=artifact_ids[1]),1)
        self.assertEqual(run_extract(self.store,self.sources,source_id='absent-source'),0)

    def test_judgment_and_statute_ocr_thresholds_have_distinct_hard_gates(self):
        d=self.eligible(self.make_doc());d['ocr_confidence']=92
        self.assertNotIn('extraction_quality_requires_review',validate_document(d,self.s,self.store))
        judgment=copy.deepcopy(d);judgment['document_type']='judgment'
        self.assertIn('extraction_quality_requires_review',validate_document(judgment,self.s,self.store))
        self.store.settings['quality_thresholds']['judgment']['min_ocr_confidence']=90
        self.assertNotIn('extraction_quality_requires_review',validate_document(judgment,self.s,self.store))

    def test_review_queue_is_targeted_sanitized_and_creates_no_attestations(self):
        d=self.make_doc();d.update(critical_conflicts=['synthetic-conflict'],reidentification_review_required=True)
        self.store.save_document(d,'fixture-risk')
        result=review_queue(self.store,self.sources);item=result['items'][0]
        self.assertEqual(result['documents'],1);self.assertEqual(result['approvals_created'],0)
        self.assertFalse(item['eligible']);self.assertGreaterEqual(item['priority'],180)
        text=json.dumps(result);self.assertNotIn(fixtures.TEXT,text);self.assertNotIn('https:',text)
        self.assertIn('not_representative',result['selection_method'])
        self.assertFalse(list(self.store.documents())[0].get('reviews'))

    def test_quality_components_keep_hard_gates_and_unknowns_separate(self):
        d=self.make_doc();review_queue(self.store,self.sources)
        r=json.loads((self.store.root/'reports/quality_components.json').read_text());c=r['components'][0]
        self.assertEqual(c['characters'],len(d['text']));self.assertEqual(c['segments'],len(d['segments']))
        self.assertIsNone(c['ocr_confidence']);self.assertIsNone(r['composite_legal_accuracy_score'])
        self.assertTrue(all(v=='pending' for v in c['review_states'].values()))
        self.assertFalse(any(c['review_attestation_present'].values()))
        self.assertFalse(c['interval_verified']);self.assertFalse(c['eligible'])
        self.assertEqual(r['documents'],r['eligible']+r['excluded'])
        # Authority and source rights are independently recorded, never averaged.
        self.assertIn('authority_tier',c);self.assertIn('rights_approved',c)

    def test_review_outcomes_and_prior_attestations_remain_distinct(self):
        d=self.make_doc()
        for outcome,expected in [('accept','approved'),('correct','pending'),('reject','rejected'),('unresolved','pending')]:
            r=dict(document_id=d['id'],revision_id=d['revision_id'],content_hash=d['content_hash'],
                   reviewer_id='synthetic-only-reviewer',reviewer_category='qualified_legal',
                   reviewed_at=date.today().isoformat(),outcome=outcome,evidence='Synthetic attestation only.',
                   fields=['factual_verification'],metadata={})
            apply_reviews(self.store,[r])
            current=next(self.store.documents())
            self.assertEqual(current['factual_verification'],expected)
            self.assertTrue(current['excluded_from_training'])
        self.assertEqual([r['outcome'] for r in current['review_history']],['accept','correct','reject','unresolved'])
        self.assertEqual(current['privacy_status'],'pending')

    def test_committed_lease_survives_real_abrupt_child_exit(self):
        # No mocks: a separate process commits a lease, then exits without closing SQLite.
        script='''
import os,sys
from legal_dataset.storage import Store
from legal_dataset.tests.test_pipeline import source
s=Store(sys.argv[1]);s.enqueue(source(True),'https://fixture.example/restart');s.claim()
with s.db:s.db.execute("UPDATE queue SET lease_until='2000-01-01'")
os._exit(23)
'''
        p=subprocess.run([sys.executable,'-c',script,str(self.store.root)],capture_output=True,timeout=10)
        self.assertEqual(p.returncode,23)
        self.assertEqual(self.store.recover(),1)
        item=self.store.claim();self.assertEqual(item['url'],'https://fixture.example/restart')
        self.assertIsNone(self.store.claim());self.assertTrue(self.store.audit()['valid'])

    def test_partial_export_never_becomes_final_or_silently_overwrites(self):
        self.eligible(self.make_doc());partial=self.store.root/'releases/.partial-interrupted'
        partial.mkdir();(partial/'partial.txt').write_text('synthetic incomplete output')
        with self.assertRaisesRegex(ValueError,'partial_export_exists_review_required'):
            export(self.store,self.sources,'interrupted')
        self.assertEqual((partial/'partial.txt').read_text(),'synthetic incomplete output')
        self.assertFalse((self.store.root/'releases/interrupted').exists())
