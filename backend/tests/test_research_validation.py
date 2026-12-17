import csv
import json
import tempfile
import unittest
from datetime import datetime, timezone
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZipFile

from fastapi import HTTPException
from openpyxl import load_workbook
from pydantic import ValidationError

from app.schemas.research import ValidationInput
from app.services.research_export import protocol_rows, write_export
from app.services.research_validation import personal_review


class PersonalValidationTests(unittest.TestCase):
    def setUp(self):
        self.codes = ['E202', 'E211', 'E250', 'E300', 'E450(II)']
        self.exclusions = [{'e_code': code} for code in self.codes]
        now = datetime.now(timezone.utc)
        self.now = now
        result = {'raw_ingredient_text': 'Исходный OCR', 'analysis': {
            'tokens': ['сырье'], 'matched': [{'code': 'E202'}, {'code': 'E250'}, {'code': 'E999'}]},
            'app_detected_e_codes': ['E202', 'E250', 'E450(I)', 'E999']}
        self.run = {'id': 'r', 'scenario': 'comparison', 'stage': 'completed',
                    'exclusions': self.exclusions, 'app_started_at': now, 'app_finished_at': now,
                    'barcode_started_at': now, 'barcode_finished_at': now,
                    'photos': [{'id': 'photo'}], 'audit': [],
                    'attempts': [{'id': 'a', 'photo_id': 'photo', 'status': 'success', 'displayed_at': now,
                                  'result': result}],
                    'barcode_attempts': [{'id': 'b', 'status': 'success', 'displayed_at': now, 'result': result}]}

    def test_requires_explicit_complete_profile_and_derives_status(self):
        for answers in (None, {}, {'E202': 'present'},
                        {**dict.fromkeys(self.codes, 'absent'), 'E999': 'present'}):
            with self.assertRaises(HTTPException):
                personal_review(self.exclusions, answers)
        with self.assertRaises(ValidationError):
            ValidationInput(revision=0, personal_e_answers={'E202': 'maybe'})
        absent = dict.fromkeys(self.codes, 'absent')
        self.assertEqual(personal_review(self.exclusions, absent), ('confirmed', []))
        self.assertEqual(personal_review(self.exclusions, {**absent, 'E202': 'present'}), ('confirmed', ['E202']))
        self.assertEqual(personal_review(self.exclusions, {**absent, 'E202': 'present', 'E211': 'unknown'}),
                         ('clarification', ['E202']))
        self.assertEqual(personal_review(self.exclusions, dict.fromkeys(self.codes, 'unknown')), ('clarification', []))

    def test_confirmed_empty_reference_is_not_unreviewed(self):
        validation = {'status': 'confirmed', 'ground_truth_e_codes': [],
                      'personal_e_answers': dict.fromkeys(self.codes, 'absent')}
        _, pairs, case = protocol_rows({**self.run, 'validation': validation})
        self.assertEqual(case['ground_truth_e_codes'], [])
        self.assertEqual([p['classification'] for p in pairs[:5]], ['FP', 'TN', 'FP', 'TN', 'TN'])
        self.assertTrue(all(p['include_primary'] for p in pairs))
        for status in ('unreviewed', 'clarification', 'unverifiable'):
            _, pairs, _ = protocol_rows({**self.run, 'validation': {'status': status, 'ground_truth_e_codes': []}})
            self.assertTrue(all(p['ground_truth_present'] is None and not p['include_primary'] for p in pairs))

    def test_partial_uncertainty_excludes_only_unknown_pair_for_ocr_and_barcode(self):
        answers = dict(zip(self.codes, ['present', 'present', 'absent', 'absent', 'unknown']))
        status, truth = personal_review(self.exclusions, answers)
        validation = {'status': status, 'ground_truth_e_codes': truth, 'personal_e_answers': answers}
        checks, pairs, case = protocol_rows({**self.run, 'validation': validation})
        self.assertEqual([p['classification'] for p in pairs], ['TP', 'FN', 'FP', 'TN', None] * 2)
        self.assertEqual([p['include_primary'] for p in pairs], [True, True, True, True, False] * 2)
        self.assertTrue(all(p['validation_source'] == 'personal_review' for p in pairs))
        self.assertEqual(case['ground_truth_e_codes'], ['E202', 'E211'])
        self.assertEqual(checks[0]['app_detected_e_codes'], ['E202', 'E250', 'E450(I)', 'E999'])
        self.assertNotIn('E999', [p['e_code'] for p in pairs])
        failed = {**self.run, 'attempts': [{'id':'a','photo_id':'photo','status':'error'}], 'validation': validation}
        _, pairs, _ = protocol_rows(failed)
        self.assertEqual([p['classification'] for p in pairs[:5]], ['FN', 'FN', None, None, None])
        self.assertEqual([p['include_supplementary'] for p in pairs[:5]], [True, True, False, False, False])

    def test_legacy_intersection_and_strict_subtype_canonicalization(self):
        original = ['Е 202', 'E450(i)', 'E999']
        validation = {'status': 'confirmed', 'ground_truth_e_codes': original, 'revision': 1}
        _, pairs, case = protocol_rows({**self.run, 'validation': validation})
        self.assertEqual(case['ground_truth_e_codes'], ['E202'])
        self.assertEqual(pairs[-1]['classification'], 'TN')
        self.assertEqual(pairs[0]['validation_source'], 'legacy')
        self.assertIsNone(pairs[0]['personal_e_answer'])
        self.assertEqual(validation['ground_truth_e_codes'], original)
        codes = ['E450', 'E450(I)', 'E450(II)', 'E160A']
        self.run['exclusions'] = [{'e_code': code} for code in codes]
        self.run['attempts'][0]['result']['app_detected_e_codes'] = ['Е 450(i)', 'E160а']
        validation = {'status': 'confirmed', 'ground_truth_e_codes': ['E450', 'E450(ii)', 'E160a']}
        _, pairs, _ = protocol_rows({**self.run, 'validation': validation})
        self.assertEqual([p['classification'] for p in pairs[:4]], ['FN', 'FP', 'FN', 'TP'])

    def test_export_preserves_original_lists_and_full_ocr(self):
        legacy_codes = ['E202', 'E999']
        legacy = {'status': 'confirmed', 'ground_truth_e_codes': legacy_codes, 'revision': 1}
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'export.zip'
            write_export(target, [{**self.run, 'validation': legacy}], [], False, True)
            with ZipFile(target) as z:
                data = json.loads(z.read('data.json'))[0]
                self.assertEqual(data['validation']['ground_truth_e_codes'], legacy_codes)
                self.assertEqual(data['attempts'][0]['result']['raw_ingredient_text'], 'Исходный OCR')
                pairs = list(csv.DictReader(StringIO(z.read('e_detections.csv').decode('utf-8-sig'))))
                self.assertEqual(len(pairs), 10)
                self.assertNotIn('E999', [p['e_code'] for p in pairs])
                cases = list(csv.DictReader(StringIO(z.read('cases.csv').decode('utf-8-sig'))))
                self.assertEqual(json.loads(cases[0]['ground_truth_e_codes']), ['E202'])
                book = load_workbook(BytesIO(z.read('research.xlsx')), read_only=True)
                self.assertIn('e_detections', book.sheetnames)
                self.assertIn('validations', book.sheetnames)
                book.close()
