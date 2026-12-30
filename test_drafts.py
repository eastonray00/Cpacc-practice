import copy
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

from application import create_app, set_instructor
from drafts import MAX_UPLOAD_BYTES
from records import ROOT


class DraftImportTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config = dict(DATABASE=str(Path(self.temp.name) / 'test.db'), TESTING=True, SESSION_COOKIE_SECURE=False)
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        self.store = self.app.extensions['records']
        set_instructor(self.store, 'teacher', 'test password only 123')
        self.bank = json.loads((ROOT / 'question_banks/domain1Quiz1.json').read_text(encoding='utf-8'))

    def tearDown(self):
        self.temp.cleanup()

    def token(self, page):
        return re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]

    def login(self):
        token = self.token(self.client.get('/instructor/login'))
        self.client.post('/instructor/login', data=dict(csrf_token=token, username='teacher', password='test password only 123'))

    def upload(self, raw=None, filename='bank.json', **changes):
        values = dict(title='Imported practice', category='domain-1', kind='practice',
                      csrf_token=self.token(self.client.get('/instructor/drafts/import')))
        values.update(changes)
        values['bank'] = (io.BytesIO(raw if raw is not None else json.dumps(self.bank).encode()), filename)
        return self.client.post('/instructor/drafts/import', data=values)

    def count(self):
        with self.store.connect() as db:
            return db.execute('SELECT count(*) FROM quiz_drafts').fetchone()[0]

    def test_authentication_csrf_and_private_drafts(self):
        for path in ['/instructor/drafts', '/instructor/drafts/import', '/instructor/drafts/unknown']:
            self.assertEqual(self.client.get(path).status_code, 302)
        self.assertEqual(self.client.post('/instructor/drafts/import').status_code, 302)
        self.login()
        self.assertEqual(self.upload(csrf_token='wrong').status_code, 400)
        self.assertEqual(self.count(), 0)
        self.bank['quizId'] = 'private-bank'
        response = self.upload()
        self.assertEqual(response.status_code, 303)
        self.assertIn('Proposed correct answer', self.client.get(response.location).text)
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get(response.location).status_code, 302)
        self.assertNotIn('Imported practice', anonymous.get('/').text)
        self.assertEqual(anonymous.get('/quizzes/private-bank').status_code, 404)
        self.assertEqual(anonymous.get('/api/config?quizId=private-bank').status_code, 404)
        self.assertEqual(anonymous.post('/api/attempts', json={'quizId': 'private-bank', 'student': {'name': 'Test', 'studentId': 'TEST'}}).status_code, 404)
        self.assertEqual(anonymous.get('/drafts.py').status_code, 404)

    def test_import_bom_repeated_upload_persistence_and_original_grades(self):
        attempt = self.store.start({'name': 'Test', 'studentId': 'TEST'})
        receipt = self.store.submit(attempt['attemptId'], {})
        original_catalog = copy.deepcopy(self.app.extensions['quizzes'])
        self.login()
        first = self.upload(raw=b'\xef\xbb\xbf' + json.dumps(self.bank).encode())
        self.assertEqual(first.status_code, 303)
        self.assertEqual(self.upload().location, first.location)
        self.assertEqual(self.count(), 1)
        page = self.client.get(first.location)
        self.assertIn('50', page.text)
        self.assertIn('Saved as a private draft', page.text)
        self.assertIn('Imported practice', self.client.get('/instructor/drafts').text)
        self.assertEqual(self.app.extensions['quizzes'], original_catalog)
        self.assertEqual(self.store.receipt(attempt['attemptId']), receipt)
        self.assertEqual(self.client.get('/api/config').json['passPercent'], 80)
        restarted = create_app(self.config)
        with restarted.extensions['records'].connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM quiz_drafts').fetchone()[0], 1)
        self.bank['questions'][0]['explanation'] += ' Revised.'
        self.assertNotEqual(self.upload().location, first.location)
        self.assertEqual(self.count(), 2)

    def test_invalid_files_and_metadata_save_nothing(self):
        self.login()
        for raw, message in [(b'{', 'line 1'), (b'\xff', 'UTF-8'), (b'[]', 'object'),
                             (b'{"quizId":"a","quizId":"b"}', 'Duplicate JSON field'),
                             (b'{"extra":NaN}', 'NaN'), (b'[' * 100 + b'0' + b']' * 100, 'nested levels'),
                             (b'{"extra":"\\ud800"}', 'Unicode')]:
            with self.subTest(raw=raw[:30]):
                response = self.upload(raw=raw)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.text)
        for changes in [dict(title=' '), dict(category='invalid'), dict(kind='invalid'), dict(filename='questions.xlsx')]:
            self.assertEqual(self.upload(**changes).status_code, 400)
        for mutation, message in [
            (lambda b: b.update(questionCount=4), 'questionCount'),
            (lambda b: b['questions'][0].update(correctAnswers=['Z']), 'existing choices'),
            (lambda b: b['questions'][0].update(questionType='single', correctAnswers=['A', 'B']), 'single-answer'),
            (lambda b: b['questions'][1].update(id=b['questions'][0]['id']), 'unique'),
            (lambda b: b.update(quizId='../bank'), 'quizId')]:
            bank = copy.deepcopy(self.bank)
            mutation(bank)
            result = self.upload(raw=json.dumps(bank).encode())
            self.assertEqual(result.status_code, 400)
            self.assertIn(message, result.text)
        self.assertEqual(self.count(), 0)

    def test_size_limits_and_error_form(self):
        self.login()
        for length, code in [(MAX_UPLOAD_BYTES + 1, 400), (MAX_UPLOAD_BYTES + 65000, 413)]:
            result = self.upload(raw=b' ' * length)
            # Werkzeug spools large multipart test requests to a temporary file.
            with result.request.input_stream, result:
                self.assertEqual(result.status_code, code)
                self.assertIn('1 MiB', result.text)
                self.assertIn('The draft was not imported', result.text)
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.client.post('/api/attempts', data=' ' * 64001, content_type='application/json').status_code, 413)

    def test_text_is_escaped_and_failed_upload_keeps_fields(self):
        self.login()
        self.bank['questions'][0]['question'] = '<script>alert(1)</script>'
        response = self.upload(title='<img src=x onerror=alert(1)>')
        page = self.client.get(response.location)
        self.assertNotIn('<script>', page.text)
        self.assertNotIn('<img ', page.text)
        self.assertIn('&lt;script&gt;', page.text)
        result = self.upload(raw=b'{', title='Keep this title', category='other-at')
        self.assertIn('value="Keep this title"', result.text)
        self.assertIn('value="other-at" selected', result.text)
        self.assertIn('choose the file again', result.text)
        self.assertEqual(self.client.get('/instructor/drafts/unknown').status_code, 404)


if __name__ == '__main__':
    unittest.main()
