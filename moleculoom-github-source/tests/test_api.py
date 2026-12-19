import os
import unittest
from unittest.mock import patch

import fitz
from fastapi.testclient import TestClient

from app.accounts import get_current_user
from app.main import app, _label_result


class StubResponse:
    status_code = 200
    is_error = False

    def json(self):
        return {"choices": [{"message": {"content": "Generated study response."}}]}


class StubClient:
    calls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return StubResponse()


class PharmaMindApiTests(unittest.TestCase):
    def setUp(self):
        self.original_overrides = app.dependency_overrides.copy()
        app.dependency_overrides[get_current_user] = lambda: {"openId": "unit-test-user", "name": "Unit Test", "loginProvider": "manus"}
        self.client = TestClient(app)
        StubClient.calls = []

    def tearDown(self):
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.original_overrides)

    def test_ai_and_pdf_endpoints_reject_unauthenticated_requests(self):
        app.dependency_overrides.pop(get_current_user, None)
        self.assertEqual(self.client.post('/api/ai/chat', json={'messages': [{'role': 'user', 'content': 'hi'}]}).status_code, 401)
        self.assertEqual(self.client.post('/api/ai/notes', json={'mode': 'Revision notes', 'topic': 'ADME'}).status_code, 401)
        self.assertEqual(self.client.post('/api/notes/pdf', files={'file': ('notes.pdf', b'%PDF-1.4', 'application/pdf')}).status_code, 401)

    def test_health_reports_ai_availability_from_server_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['status'], 'ok')
        self.assertEqual(response.json()['aiMode'], 'unavailable')

    def test_models_are_only_advertised_when_managed_ai_is_configured(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.client.get('/api/ai/models')
        self.assertFalse(response.json()['available'])
        self.assertEqual(response.json()['models'], [])

    def test_chat_calls_selected_gpt_model_through_server_credentials(self):
        with patch.dict(os.environ, {'MANUS_API_URL': 'https://ai.example', 'MANUS_API_KEY': 'server-secret'}, clear=True), \
             patch('app.main.httpx.AsyncClient', StubClient):
            response = self.client.post('/api/ai/chat', json={
                'model': 'gpt-5-mini', 'detail': 'Detailed',
                'messages': [{'role': 'user', 'content': 'Explain bioavailability.'}],
            })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['provider'], 'ChatGPT')
        self.assertEqual(response.json()['text'], 'Generated study response.')
        url, call = StubClient.calls[0]
        self.assertEqual(url, 'https://ai.example/v1/chat/completions')
        self.assertEqual(call['headers']['Authorization'], 'Bearer server-secret')
        self.assertEqual(call['json']['model'], 'gpt-5-mini')

    def test_note_generation_calls_selected_gemini_model(self):
        with patch.dict(os.environ, {'MANUS_API_URL': 'https://ai.example', 'MANUS_API_KEY': 'server-secret'}, clear=True), \
             patch('app.main.httpx.AsyncClient', StubClient):
            response = self.client.post('/api/ai/notes', json={
                'model': 'gemini-3.5-flash-lite', 'topic': 'Bioavailability',
                'mode': 'Revision notes', 'source_text': 'Study text excerpt.',
            })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['provider'], 'Gemini')
        self.assertEqual(response.json()['text'], 'Generated study response.')
        self.assertEqual(StubClient.calls[0][1]['json']['model'], 'gemini-3.5-flash-lite')

    def test_unsupported_model_is_rejected(self):
        response = self.client.post('/api/ai/chat', json={
            'model': 'unknown-model', 'messages': [{'role': 'user', 'content': 'Hello'}],
        })
        self.assertEqual(response.status_code, 400)

    def test_label_mapping_keeps_absent_fields_empty(self):
        mapped = _label_result({'results': [{'openfda': {'generic_name': ['Example'], 'brand_name': ['Example Brand']}, 'indications_and_usage': ['Example labeled use.']}]})
        self.assertEqual(mapped['generic'], 'Example')
        self.assertEqual(mapped['brand'], 'Example Brand')
        self.assertEqual(mapped['indications'], 'Example labeled use.')
        self.assertIsNone(mapped['mechanism'])
        self.assertIn('not medical advice', mapped['disclaimer'].lower())

    def test_label_mapping_prefers_the_closest_name_match(self):
        mapped = _label_result({'results': [
            {'openfda': {'generic_name': ['SITAGLIPTIN AND METFORMIN HYDROCHLORIDE']}},
            {'openfda': {'generic_name': ['METFORMIN HYDROCHLORIDE']}},
        ]}, 'metformin')
        self.assertEqual(mapped['generic'], 'METFORMIN HYDROCHLORIDE')

    def test_non_pdf_upload_is_rejected(self):
        response = self.client.post('/api/notes/pdf', files={'file': ('notes.txt', b'not a pdf', 'text/plain')})
        self.assertEqual(response.status_code, 415)

    def test_valid_pdf_text_is_extracted_without_persisting(self):
        document = fitz.open()
        document.new_page().insert_text((72, 72), 'Sample pharmaceutical study notes.')
        payload = document.tobytes()
        document.close()
        response = self.client.post('/api/notes/pdf', files={'file': ('study.pdf', payload, 'application/pdf')})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['pages'], 1)
        self.assertIn('pharmaceutical study notes', result['text'].lower())
        self.assertIn('only', result['message'].lower())


if __name__ == '__main__':
    unittest.main()
