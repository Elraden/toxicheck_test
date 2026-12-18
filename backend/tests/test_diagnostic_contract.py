import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.identity_dependencies import cookie_name
from app.db.session import get_catalog_session, get_identity_session
from app.main import create_app
from app.schemas.identity import SessionUser
from app.schemas.ocr import OcrResult
from app.services.identity import IdentityService, Principal

TECH = {"confidence": 0.87, "processingTimeMs": 123,
        "engineVersion": "synthetic-test", "queuedForReview": 2,
        "reviewQueueStatus": "available"}


class DiagnosticContractTests(unittest.TestCase):
    def setUp(self):
        app = create_app()
        async def db():
            yield AsyncMock()
        app.dependency_overrides[get_catalog_session] = db
        app.dependency_overrides[get_identity_session] = db
        self.client = self.enterContext(TestClient(app, raise_server_exceptions=False,
                                                   base_url="https://testserver"))
        self.read = self.enterContext(patch.object(IdentityService, "read", new_callable=AsyncMock,
                                                  return_value=None))
        self.ocr = self.enterContext(patch("app.api.routes.scan.OcrService.recognize_image",
                                           new_callable=AsyncMock))
        self.ocr.return_value = OcrResult(status="needs_retake", rawText="noise",
                                          requestId="synthetic-request", **TECH)
        self.enterContext(patch("app.api.routes.scan.process_ocr_result",
                                new_callable=AsyncMock, return_value=None))

    def request(self, source="browser_camera"):
        return self.client.post("/api/scan/composition",
                                json={"imageBase64": "aW1hZ2U=", "captureSource": source})

    def public(self):
        response = self.request()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(TECH.keys().isdisjoint(response.json()))

    def test_diag_001_anonymous(self):
        self.public()

    def test_diag_002_guest(self):
        self.client.cookies.set(cookie_name("guest"), "synthetic-guest")
        guest = Principal(str(uuid4()), SessionUser(id=uuid4(), role="user",
                          account_kind="guest"), "csrf", "guest")
        async def read(token, kind):
            return guest if kind == "guest" else None
        self.read.side_effect = read
        self.public()

    def test_diag_003_expired(self):
        self.client.cookies.set(cookie_name("admin"), "synthetic-expired")
        self.public()
        self.read.assert_any_await("synthetic-expired", "admin")

    def test_diag_004_revoked(self):
        self.client.cookies.set(cookie_name("admin"), "synthetic-revoked")
        self.public()
        self.read.assert_any_await("synthetic-revoked", "admin")

    def test_diag_005_admin(self):
        self.client.cookies.set(cookie_name("admin"), "synthetic-admin")
        admin = Principal(str(uuid4()), SessionUser(id=uuid4(), role="admin",
                          account_kind="account"), "csrf", "admin")
        async def read(token, kind):
            return admin if token == "synthetic-admin" and kind == "admin" else None
        self.read.side_effect = read
        response = self.request()
        self.assertEqual(response.status_code, 200)
        self.assertEqual({key: response.json()[key] for key in TECH}, TECH)
        self.read.assert_any_await("synthetic-admin", "admin")

    def test_diag_006_capture_source(self):
        for source in ("browser_camera", "native_camera", "gallery"):
            with self.subTest(source=source):
                response = self.request(source)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["captureSource"], source)

    def test_diag_007_evidence(self):
        response = self.request()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["recognizedText"], "noise")
        self.assertEqual(data["requestId"], "synthetic-request")
        self.assertEqual(data["status"], "needs_retake")
        self.assertEqual(data["tokens"], ["noise"])
        self.assertIsNone(data["analysis"])
        self.assertEqual(data["flaggedHazards"], [])

    def test_diag_007_success_evidence(self):
        from app.schemas.analysis import AnalyzeIngredientsResponse, ProductVerdict
        analysis = AnalyzeIngredientsResponse(
            verdict=ProductVerdict(level="unknown", risk_score=0,
                                   title="Synthetic", description="Synthetic"),
            matched=[], unmatched=["вода"], tokens=["вода"])
        self.ocr.return_value = OcrResult(status="success", rawText="Состав: вода",
                                          compositionText="вода", allergensText="арахис",
                                          requestId="synthetic-success", **TECH)
        with patch("app.api.routes.scan.process_ocr_result", new_callable=AsyncMock,
                   return_value=analysis):
            response = self.request()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["recognizedText"], "Состав: вода")
        self.assertEqual(data["ingredientsText"], "вода")
        self.assertEqual(data["allergensText"], "арахис")
        self.assertEqual(data["requestId"], "synthetic-success")
        self.assertEqual(data["tokens"], ["вода"])
        self.assertEqual(data["analysis"]["unmatched"], ["вода"])

    def test_diag_010_identity_failure(self):
        self.client.cookies.set(cookie_name("admin"), "synthetic-admin")
        self.read.side_effect = RuntimeError("synthetic identity failure")
        response = self.request()
        self.assertIn(response.status_code, (200, 403, 500, 503))
        if response.status_code == 200:
            self.assertTrue(TECH.keys().isdisjoint(response.json()))
        else:
            for key in TECH:
                self.assertNotIn(key, response.text)
        self.read.assert_any_await("synthetic-admin", "admin")

    def test_diag_011_no_store(self):
        response = self.request()
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers.get("cache-control", "").lower())
