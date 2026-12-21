import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.schemas.analysis import AnalysisPreferences
from app.services.analysis_service import AnalysisService
from app.services.ocr_catalog import process_ocr_result
from app.services.scan_service import ScanService


@unittest.skipUnless(os.getenv("TEST_PREFERENCE_DATABASE_URL"), "Requires PostgreSQL with the ToxiCheck catalog")
class PreferenceSubtypes(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine(os.environ["TEST_PREFERENCE_DATABASE_URL"])
        self.addAsyncCleanup(engine.dispose)
        self.db = AsyncSession(engine)
        self.addAsyncCleanup(self.db.close)
        rows = await self.db.execute(text("""
            SELECT e_code, id::text FROM catalog.ingredients WHERE is_active AND e_code IS NOT NULL
        """))
        self.ids = dict(rows.all())

    def profile(self, *codes):
        return AnalysisPreferences(excludedIngredientIds=[self.ids[c] for c in codes])

    def personal(self, result):
        return {r.ingredient_id for r in result.verdict.reasons if r.severity == "personal"}

    async def test_barcode(self):
        service = ScanService(self.db)
        data = {"product": {"ingredients_text": "E450(i), E450(ii), E965(ii)"}}
        profile = self.profile("E450")
        with patch.object(service.open_food_facts, "get_product", AsyncMock(return_value=data)):
            result = await service.scan_barcode("1234567890128", profile)
        self.assertEqual(self.personal(result.analysis), {self.ids["E450(i)"], self.ids["E450(ii)"]})
        self.assertEqual(result.analysis.verdict.level, "risky_for_user")
        self.assertEqual(profile.excluded_ingredient_ids, [self.ids["E450"]])

    async def test_photo(self):
        photo = SimpleNamespace(status="success", composition_text="Е965(i), E965(ii)",
                                request_id=None, raw_text="", confidence=1.0)
        with patch("app.services.ocr_catalog.catalog_hazards", AsyncMock(return_value=[])), \
             patch("app.services.ocr_catalog.enqueue_reviews", AsyncMock(return_value=0)):
            result = await process_ocr_result(self.db, photo, self.profile("E965"))
        self.assertEqual(self.personal(result), {self.ids["E965(i)"], self.ids["E965(ii)"]})
        self.assertEqual(result.verdict.level, "risky_for_user")

    async def test_exact_and_sibling(self):
        result = await AnalysisService(self.db).analyze(
            "E450(i), E450(ii), E450, E1100, E621", self.profile("E450(i)", "E110", "E621"))
        self.assertEqual(self.personal(result), {self.ids["E450(i)"], self.ids["E621"]})
