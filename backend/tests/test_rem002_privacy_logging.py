import unittest
from unittest.mock import patch, AsyncMock, MagicMock
from types import SimpleNamespace
from app.services.ocr_service import OcrService
from app.schemas.ocr import OcrResult

MARKERS = ('REM002_RAW_SECRET', 'REM002_COMPOSITION_SECRET', 'REM002_ALLERGEN_SECRET')

class PrivacyLoggingTests(unittest.IsolatedAsyncioTestCase):
    def assert_private(self, captured):
        for marker in MARKERS:
            self.assertNotIn(marker, '\n'.join(captured.output))

    def test_result_logging(self):
        for mode in ('http','embedded'):
            for status in ('success','needs_retake','error'):
                with self.subTest(mode=mode,status=status):
                    result=OcrResult(status=status,rawText=MARKERS[0],compositionText=MARKERS[1],allergensText=MARKERS[2],confidence=0.8,processingTimeMs=123)
                    with self.assertLogs('app.services.ocr_service',level='INFO') as logs:
                        OcrService()._log_ocr_result(mode,result,request_id='test-id',source=MARKERS[0])
                    self.assert_private(logs)
                    self.assertIn('processing_time_ms=123',' '.join(logs.output))
                    self.assertIn('status='+status,' '.join(logs.output))

    async def test_embedded_failure(self):
        with patch.object(OcrService,'_recognize_embedded_sync',side_effect=RuntimeError(' '.join(MARKERS))):
            with self.assertLogs('app.services.ocr_service',level='INFO') as logs:
                result=await OcrService()._recognize_embedded('YQ==',MARKERS[0])
        self.assertEqual(result.status,'ocr_unavailable')
        self.assert_private(logs)
        self.assertIn('RuntimeError',' '.join(logs.output))

    async def test_http_rejected_composition(self):
        from app.services import ocr_service as module
        response=MagicMock()
        response.json.return_value={'status':'success','processing_time_ms':123,'ocr':{'raw_text':MARKERS[0]},'extracted_composition':MARKERS[1],'extracted_allergens':MARKERS[2]}
        client=MagicMock(); client.__aenter__=AsyncMock(return_value=SimpleNamespace(post=AsyncMock(return_value=response))); client.__aexit__=AsyncMock(return_value=False)
        with patch.object(module,'settings',SimpleNamespace(ocr_mode='http',ocr_service_url='https://example.invalid')), patch.object(module.httpx,'AsyncClient',return_value=client), patch.object(module,'clean_composition_text',side_effect=lambda x:x), patch.object(module,'clean_raw_ocr_text',side_effect=lambda x:x), patch.object(module,'is_probable_composition_text',return_value=False):
            with self.assertLogs('app.services.ocr_service',level='INFO') as logs:
                result=await OcrService().recognize_image('YQ==',MARKERS[0])
        self.assertEqual(result.status,'success')
        self.assertEqual(result.raw_text,MARKERS[0])
        self.assertEqual(result.allergens_text,MARKERS[2])
        self.assert_private(logs)
        self.assertIn('reason=not_probable',' '.join(logs.output))

    async def test_embedded_success_metrics(self):
        from app.services import ocr_service as module
        metrics = {'blur_score': 12.5, 'contrast_score': 20.0,
                   'median_word_height_px': 17.0, 'upscale_factor': 2.0,
                   'applied_clahe': False, 'applied_sharpen': True,
                   MARKERS[0]: 42, 'unexpected': MARKERS[1]}
        engine = SimpleNamespace(decode_base64_image=lambda _: object(),
            adaptive_enhance=lambda _: (object(), metrics),
            run_ocr=lambda _: (MARKERS[0], 0.9), CONFIDENCE_RETAKE_THRESHOLD=0.45,
            extract_composition_block=lambda _: MARKERS[1],
            extract_allergens_block=lambda _: MARKERS[2])
        with patch.object(module, '_load_embedded_ocr_module', return_value=engine), patch.object(module, 'clean_composition_text', side_effect=lambda x:x), patch.object(module, 'clean_raw_ocr_text', side_effect=lambda x:x):
            with self.assertLogs('app.services.ocr_service', level='INFO') as logs:
                result = await OcrService()._recognize_embedded('YQ==', MARKERS[0])
        self.assertEqual(result.status, 'success')
        self.assertEqual(result.composition_text, MARKERS[1])
        self.assertEqual(result.preprocessing, metrics)
        self.assert_private(logs)
        for key in ('blur_score', 'contrast_score', 'median_word_height_px', 'upscale_factor', 'applied_clahe', 'applied_sharpen'):
            self.assertIn(f'{key!r}: {metrics[key]!r}', '\n'.join(logs.output))

    async def test_catalog_route_logging(self):
        from app.api.routes import scan
        from app.schemas.scan import CompositionScanRequest
        from app.schemas.analysis import AnalyzeIngredientsResponse, ProductVerdict
        from app.schemas.ingredients import MatchedIngredientOut
        result = OcrResult(status='success', rawText=MARKERS[0],
                           compositionText=MARKERS[1], allergensText=MARKERS[2])
        analysis = AnalyzeIngredientsResponse(
            verdict=ProductVerdict(level='unknown', risk_score=0,
                                   title='Synthetic', description='Synthetic'),
            matched=[MatchedIngredientOut(ingredient_id=MARKERS[0], name=MARKERS[1],
                raw_text=MARKERS[2], matched_by="exact", match_score=1.0,
                severity="unknown")], unmatched=[MARKERS[1], MARKERS[2]])
        payload = CompositionScanRequest(imageBase64='YQ==', captureSource=MARKERS[0])
        session = object()
        with patch.object(scan.OcrService, 'recognize_image', new=AsyncMock(return_value=result)), \
             patch.object(scan, 'process_ocr_result', new=AsyncMock(return_value=analysis)) as process:
            with self.assertLogs(scan.__name__, level='INFO') as logs:
                response = await scan.scan_composition(payload, session)
        process.assert_awaited_once_with(session, result, payload.preferences)
        self.assert_private(logs)
        self.assertIn('matched_count=1 unmatched_count=2', '\n'.join(logs.output))
        self.assertEqual(response.recognized_text, MARKERS[0])
        self.assertEqual(response.ingredients_text, MARKERS[1])
        self.assertEqual(response.allergens_text, MARKERS[2])
        self.assertEqual(response.analysis, analysis)
        self.assertEqual(response.analysis.matched[0].raw_text, MARKERS[2])
