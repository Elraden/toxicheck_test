import base64
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zipfile import ZipFile

from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import settings
from app.db.session import get_identity_session
from app.main import create_app
from app.schemas.research import StageInput, PhotoInput, RESEARCH_PHOTO_MAX_BYTES
from pydantic import ValidationError
from app.services.research_service import transition, normalize_codes
from app.services.research_storage import decode_photo, decode_prepared_photo, store_photo, photo_path
from app.services.research_export import cell, write_export, protocol_rows


class ResearchRulesTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.run = {'revision': 2, 'stage': 'manual_active', 'exclusions': [{'e_code': 'E202'}],
                    'manual_started_at': self.now - timedelta(seconds=42)}

    def test_manual_finish_requires_all_answers_not_search_response(self):
        for data in ({'answers': {}}, {'answers': {'E211': 'absent'}, 'external_search_used': False}):
            with self.assertRaises(HTTPException):
                transition(self.run, StageInput(revision=2, action='finish_manual', **data), self.now)
        result = transition(self.run, StageInput(revision=2, action='finish_manual', answers={'E202': 'unknown'}), self.now)
        self.assertEqual(result['stage'], 'app_ready')
        self.assertEqual(result['manual_duration_ms'], 42000)
        self.assertIsNone(result['external_search_used'])
        run = {**self.run, **result, 'scenario': 'comparison'}
        later = self.now + timedelta(seconds=20)
        with self.assertRaises(HTTPException):
            transition(run, StageInput(revision=2, action='start_app'), later)
        with self.assertRaises(HTTPException):
            transition(run, StageInput(revision=2, action='save_external_search'), later)
        for response in (True, False):
            changes = transition(run, StageInput(revision=2, action='save_external_search', external_search_used=response), later)
            self.assertEqual(changes, {'external_search_used': response})
            start = transition({**run, **changes}, StageInput(revision=2, action='start_app'), later)
            self.assertEqual(start, {'stage': 'app_active', 'app_started_at': later})
            self.assertEqual({**run, **changes, **start}['manual_duration_ms'], 42000)

    def test_legacy_inline_search_response_remains_supported(self):
        result = transition(self.run, StageInput(revision=2, action='finish_manual', answers={'E202': 'present'}, external_search_used=False), self.now)
        self.assertIs(result['external_search_used'], False)
        self.assertEqual(result['manual_duration_ms'], 42000)

    def test_ocr_finish_does_not_require_or_overwrite_answers(self):
        attempt_id = uuid4()
        run = {**self.run, 'stage': 'app_active', 'app_started_at': self.now - timedelta(seconds=12),
               'manual_answers': {'E202': 'unknown'}, 'app_answers': {'E202': 'absent'}}
        for required, expected in ((True, 'barcode_ready'), (False, 'labeling')):
            for answers in ({}, {'E202': 'present'}):
                changes = transition({**run, 'barcode_required': required}, StageInput(
                    revision=2, action='finish_app', selected_attempt_id=attempt_id, answers=answers), self.now)
                self.assertEqual(changes['stage'], expected)
                self.assertEqual(changes['app_duration_ms'], 12000)
                self.assertEqual(changes['selected_attempt_id'], attempt_id)
                self.assertNotIn('app_answers', changes)
                self.assertNotIn('manual_answers', changes)
                self.assertNotIn('external_search_used', changes)
                self.assertEqual({**run, **changes}['app_answers'], {'E202': 'absent'})

    def test_legacy_ocr_draft_does_not_overwrite_answers(self):
        run = {**self.run, 'stage': 'app_active', 'app_answers': {'E202': 'absent'}}
        changes = transition(run, StageInput(revision=2, action='save_app', answers={'E202': 'present'}), self.now)
        self.assertEqual(changes, {})

    def test_no_skipping_stages_or_stale_overwrite(self):
        for action in ('start_app', 'annotate', 'finish_app'):
            with self.assertRaises(HTTPException) as error:
                transition(self.run, StageInput(revision=2, action=action), self.now)
            self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(HTTPException):
            transition(self.run, StageInput(revision=1, action='save_manual'), self.now)

    def test_annotation_outside_timing_and_optional(self):
        run = {**self.run, 'stage': 'labeling'}
        with self.assertRaises(HTTPException):
            transition(run, StageInput(revision=2, action='annotate'), self.now)
        result = transition(run, StageInput(revision=2, action='annotate', skip_label=True), self.now)
        self.assertEqual(result['labeling_status'], 'skipped')
        self.assertNotIn('manual_duration_ms', result)

    def test_abort_never_reopens_completed_session(self):
        changes=transition(self.run, StageInput(revision=2, action='abort'), self.now)
        self.assertEqual(changes['stage'], 'aborted')
        self.assertEqual(changes['aborted_stage'], 'manual_active')
        self.assertEqual(changes['manual_duration_ms'],42000)
        self.assertNotIn('app_duration_ms',changes)
        with self.assertRaises(HTTPException):
            transition({**self.run, 'stage': 'completed'}, StageInput(revision=2, action='abort'), self.now)

    def test_codes_and_invalid_codes(self):
        self.assertEqual(normalize_codes(['Е 202', 'E-202', 'e924a']), ['E202', 'E924A'])
        with self.assertRaises(HTTPException):
            normalize_codes(['сорбат калия'])

    def test_research_photo_limit_accepts_large_images_and_rejects_oversize(self):
        output = BytesIO()
        Image.new('RGB', (2400, 2000), 'white').save(output, 'PNG', compress_level=0)
        data = output.getvalue()
        self.assertGreater(len(data), 12 * 1024 * 1024)
        self.assertLess(len(data), RESEARCH_PHOTO_MAX_BYTES)
        photo = PhotoInput(id=uuid4(), image_base64='data:image/png;base64,'+base64.b64encode(data).decode())
        self.assertEqual(decode_photo(photo.image_base64), (data,'image/png'))
        too_large = base64.b64encode(b'x' * (RESEARCH_PHOTO_MAX_BYTES + 1)).decode()
        with self.assertRaises(HTTPException):
            decode_photo(too_large)
        with self.assertRaises(ValidationError):
            PhotoInput(id=uuid4(),image_base64='a'*(4*((RESEARCH_PHOTO_MAX_BYTES+2)//3)+129))

    def test_prepared_photo_validation_preserves_jpeg_bytes(self):
        image = BytesIO()
        Image.new('RGB', (100, 60), 'white').save(image, 'JPEG', quality=92)
        raw = image.getvalue()
        value = 'data:image/jpeg;base64,' + base64.b64encode(raw).decode()
        self.assertEqual(decode_prepared_photo(value), raw)
        for size, fmt in (((3001, 10), 'JPEG'), ((100, 60), 'PNG')):
            invalid = BytesIO()
            Image.new('RGB', size, 'white').save(invalid, fmt)
            with self.assertRaises(HTTPException):
                decode_prepared_photo(base64.b64encode(invalid.getvalue()).decode())
        with self.assertRaises(HTTPException):
            decode_prepared_photo('not base64')

    def test_photo_validation_and_immutable_ids(self):
        with self.assertRaises(HTTPException):
            decode_photo(base64.b64encode(b'<svg></svg>').decode())
        output = BytesIO(); Image.new('RGB', (10, 10), 'white').save(output, 'PNG')
        data = output.getvalue()
        self.assertEqual(decode_photo(base64.b64encode(data).decode()), (data, 'image/png'))
        with tempfile.TemporaryDirectory() as folder, patch.object(settings, 'research_storage_dir', folder):
            id = uuid4(); store_photo(id, data); store_photo(id, data)
            with self.assertRaises(HTTPException):
                store_photo(id, b'other')
            with self.assertRaises(ValueError):
                photo_path('../../secret')

    def test_protocol_export_separates_success_failure_and_unknown_truth(self):
        run={'id':'r','exclusions':[{'e_code':'E202'},{'e_code':'E211'}],
             'app_started_at':self.now,'app_finished_at':self.now,'app_duration_ms':100,
             'selected_attempt_id':'a','validation':{'status':'confirmed','ground_truth_e_codes':['E202']},
             'photos':[{'id':'p1'},{'id':'p2'}],
             'attempts':[{'id':'b','photo_id':'p1','status':'error','app_e2e_ms':80},
                         {'id':'a','photo_id':'p2','status':'success','displayed_at':self.now,'app_e2e_ms':50,
                          'result':{'analysis':{'matched':[{'code':'E202'}]}}}]}
        checks,pairs,case=protocol_rows(run)
        self.assertEqual(len(checks),1)
        self.assertEqual(checks[0]['app_e2e_ms'],50)
        self.assertEqual(checks[0]['task_duration_ms'],100)
        self.assertEqual(case['photo_ids'],['p2'])
        self.assertEqual([x['classification'] for x in pairs],['TP','TN'])
        self.assertTrue(all(x['include_primary'] and x['include_supplementary'] for x in pairs))
        failed={**run,'selected_attempt_id':'b','attempts':list(reversed(run['attempts']))}
        checks,pairs,case=protocol_rows(failed)
        self.assertEqual(len(checks),1)
        self.assertEqual(checks[0]['status'],'failed')
        self.assertIsNone(checks[0]['app_e2e_ms'])
        self.assertEqual(checks[0]['failure_response_ms'],80)
        self.assertEqual([x['classification'] for x in pairs],['FN',None])
        self.assertFalse(any(x['include_primary'] for x in pairs))
        self.assertEqual(sum(x['include_supplementary'] for x in pairs),1)
        self.assertEqual(case['photo_ids'],['p1'])
        _,pairs,_=protocol_rows({**run,'validation':{'status':'unverifiable'}})
        self.assertTrue(all(x['classification'] is None for x in pairs))

    def test_barcode_final_result_and_skipped_or_interrupted_quality(self):
        run={'id':'r','exclusions':[{'e_code':'E202'}],
             'manual_skipped':True,'app_skipped':True,'barcode_started_at':self.now,'barcode_finished_at':self.now,
             'validation':{'status':'confirmed','ground_truth_e_codes':['E202']},
             'barcode_attempts':[{'id':'old','status':'success','displayed_at':self.now,'app_e2e_ms':50,
                                  'result':{'analysis':{'matched':[{'code':'E202'}]}}},
                                 {'id':'final','status':'success','displayed_at':self.now,'app_e2e_ms':75,
                                  'result':{'analysis':{'matched':[],'tokens':[]}}}],
             'selected_barcode_attempt_id':'final'}
        checks,pairs,_=protocol_rows(run)
        self.assertEqual([r['status'] for r in checks],['skipped','skipped','success'])
        self.assertIsNone(checks[0]['task_duration_ms'])
        self.assertEqual(checks[-1]['app_e2e_ms'],75)
        self.assertEqual(len(pairs),2)
        self.assertEqual(pairs[-1]['classification'],'FN')
        self.assertFalse(pairs[0]['include_supplementary'])
        checks,pairs,_=protocol_rows({**run,'stage':'aborted','aborted_stage':'barcode_active'})
        self.assertEqual(checks[-1]['status'],'interrupted')
        self.assertIsNone(checks[-1]['app_e2e_ms'])
        self.assertFalse(any(p['include_supplementary'] for p in pairs))
        unavailable={**run,'barcode_attempts':[{'id':'final','status':'product_not_found','product_found':False}]}
        checks,pairs,_=protocol_rows(unavailable)
        self.assertEqual(checks[-1]['status'],'no_data')
        self.assertEqual(checks[-1]['failure_kind'],'unavailable_data')
        self.assertFalse(any(p['include_supplementary'] for p in pairs))

    def test_export_contains_only_final_attempt_and_photo(self):
        run={'id':'r','attempts':[{'id':'obsolete-attempt','photo_id':'obsolete-photo','status':'error'},
                                  {'id':'current-attempt','photo_id':'current-photo','status':'success','retry_of_run_id':'obsolete-attempt'}],
             'selected_attempt_id':'current-attempt','photos':[{'id':'obsolete-photo'},{'id':'current-photo'}],
             'audit':[{'event':'attempt_recovered_without_new_timing','details':{'attempt_id':'obsolete-attempt'}}],
             'validation':None}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'export.zip'
            write_export(path,[run],[],False,False)
            with ZipFile(path) as archive:
                for name in ('data.json','experiment.json','attempts.csv','photos.csv','audit.csv','cases.csv','checks.csv'):
                    content=archive.read(name).decode('utf-8-sig')
                    self.assertNotIn('obsolete-attempt',content)
                    self.assertNotIn('obsolete-photo',content)
                self.assertIn('current-attempt',archive.read('experiment.json').decode())

    def test_export_formula_safety_and_empty_workbook(self):
        self.assertEqual(cell(' =HYPERLINK("bad")'), "' =HYPERLINK(\"bad\")")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'export.zip'
            write_export(path, [], [], False, True)
            with ZipFile(path) as archive:
                self.assertIn('research.xlsx', archive.namelist())
                self.assertIn('photos_manifest.json', archive.namelist())
            record = {'id': 'test', 'user_label_text': 'строка\x0bсостав', 'photos': [], 'attempts': [], 'audit': [], 'validation': None}
            write_export(path, [record], [], False, True)
            with ZipFile(path) as archive:
                self.assertIn(b'\\u000b', archive.read('data.json'))

    def test_research_api_is_not_public(self):
        app = create_app()
        async def fake_db():
            yield AsyncMock()
        app.dependency_overrides[get_identity_session] = fake_db
        with TestClient(app) as client:
            for path in ('/api/research/studies', '/api/research/runs', '/api/research/runs/' + str(uuid4())):
                response = client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers['cache-control'], 'no-store')
            for path in ('/api/admin/research/studies', '/api/admin/research/runs', '/api/admin/research/export'):
                self.assertEqual(client.get(path).status_code, 403)
            study = '/api/admin/research/studies/' + str(uuid4())
            self.assertEqual(client.put(study, json={'title':'Edited','instruction':'New'}).status_code, 403)
            self.assertEqual(client.post(study + '/archive', json={'confirmation':'АРХИВИРОВАТЬ'}).status_code, 403)
            self.assertEqual(client.post(study + '/restore', json={}).status_code, 403)
