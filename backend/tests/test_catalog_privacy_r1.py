import logging
import unittest
from unittest.mock import AsyncMock, MagicMock
from fastapi.testclient import TestClient
from app.main import create_app
from app.db.session import get_catalog_session

MARKER = 'SYNTHETIC_PRIVATE_R1'
PATH = '/api/preferences/catalog'


class CatalogPrivacyTests(unittest.TestCase):
    def setUp(self):
        self.session = AsyncMock()
        rows = MagicMock()
        rows.mappings.return_value.all.return_value = [dict(id='id', name='name', code=None, category='', description='', legacy_ids=['legacy'])]
        self.session.execute.return_value = rows
        self.app = create_app()
        async def session():
            yield self.session
        self.app.dependency_overrides[get_catalog_session] = session

    def test_get_post_equivalence(self):
        with TestClient(self.app) as client:
            get = client.get(PATH, params={'ids': MARKER})
            get_args = self.session.execute.await_args.args
            post = client.post(PATH, json={'ids': [MARKER]})
            post_args = self.session.execute.await_args.args
        self.assertEqual(get.status_code, 200)
        self.assertEqual(post.status_code, 200)
        self.assertEqual(get.json(), post.json())
        self.assertEqual(str(get_args[0]), str(post_args[0]))
        self.assertEqual(post_args[1], {'ids': [MARKER]})

    def test_validation(self):
        with TestClient(self.app) as client:
            for body in ({}, {'ids': MARKER}, {'ids': [MARKER]*101}, {'ids': [{'private': MARKER}]}):
                with self.subTest(body_type=type(body['ids']).__name__ if 'ids' in body else 'missing'):
                    self.assertEqual(client.post(PATH, json=body).status_code, 422)
        self.session.execute.assert_not_awaited()

    def test_access_records(self):
        logger = logging.getLogger('uvicorn.access')
        with self.assertLogs(logger, level='INFO') as logs:
            for method, status in [('GET', 200), ('GET', 422), ('POST', 500)]:
                logger.info('%s - "%s %s HTTP/%s" %d', '127.0.0.1', method, PATH+'?ids='+MARKER, '1.1', status)
        output = '\n'.join(logs.output)
        self.assertNotIn(MARKER, output)
        self.assertIn('GET '+PATH+' HTTP/1.1" 422', output)
        self.assertIn('POST '+PATH+' HTTP/1.1" 500', output)

    def test_exception_does_not_log_input(self):
        self.session.execute.side_effect = RuntimeError(MARKER)
        with self.assertLogs('app.main', level='ERROR') as logs:
            with TestClient(self.app) as client:
                result = client.post(PATH, json={'ids': [MARKER]})
        self.assertEqual(result.status_code, 500)
        self.assertNotIn(MARKER, '\n'.join(logs.output))
        self.assertIn('RuntimeError', '\n'.join(logs.output))

    def test_httpx_logs_do_not_expose_ids(self):
        with self.assertLogs('httpx', level='INFO') as logs:
            with TestClient(self.app) as client:
                success = client.get(PATH, params={'ids': MARKER})
                invalid = client.get(PATH, params=[('ids', MARKER)] * 101)
                invalid_post = client.post(PATH, json={'ids': [{'private': MARKER}]})
                post = client.post(PATH, json={'ids': [MARKER]})
                self.session.execute.side_effect = RuntimeError(MARKER)
                failed = client.post(PATH, json={'ids': [MARKER]})
        self.assertEqual([r.status_code for r in (success, invalid, invalid_post, post, failed)],
                         [200, 422, 422, 200, 500])
        output = '\n'.join(logs.output)
        self.assertNotIn(MARKER, output)
        for status in (200, 422, 500):
            self.assertIn(f'{PATH} "HTTP/1.1 {status}', output)

    def test_httpx_unrelated_logs_unchanged(self):
        logger = logging.getLogger('httpx')
        url = 'http://testserver/api/other?example=visible'
        with self.assertLogs(logger, level='INFO') as logs:
            logger.info('HTTP Request: %s %s "%s %d %s"', 'GET', url, 'HTTP/1.1', 200, 'OK')
        self.assertIn(url, logs.output[0])
