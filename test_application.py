import csv
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from application import create_app, set_instructor
from manage import import_records
from records import RecordStore


class ApplicationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = str(Path(self.temp.name) / 'database.db')
        self.app = create_app({'DATABASE': self.database, 'TESTING': True, 'SESSION_COOKIE_SECURE': False})
        self.store = self.app.extensions['records']
        set_instructor(self.store, 'teacher', 'test password only 123')
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def token(self, response):
        return re.search(r'name="csrf_token" value="([^"]+)"', response.text)[1]

    def login(self, password='test password only 123'):
        response = self.client.get('/instructor/login')
        return self.client.post('/instructor/login', data={'csrf_token': self.token(response), 'username': 'teacher', 'password': password})

    def record(self, name='Student One', student_id='ID-001', score=80):
        attempt = self.store.start({'name': name, 'studentId': student_id})
        answers = {key: value['correctChoice'] for key, value in list(self.store.questions.items())[:score]}
        return self.store.submit(attempt['attemptId'], answers)

    def test_protection_csrf_logout_and_revocation(self):
        for path in ['/instructor', '/instructor/export.csv']:
            self.assertEqual(self.client.get(path).status_code, 302)
        self.assertEqual(self.client.post('/instructor/login', data={'username': 'teacher', 'password': 'test password only 123'}).status_code, 400)
        self.assertEqual(self.login('wrong').status_code, 401)
        self.assertEqual(self.login().status_code, 302)
        page = self.client.get('/instructor')
        self.assertEqual(page.status_code, 200)
        cookie = self.client.get_cookie('cpacc_instructor').value
        self.assertEqual(self.client.post('/instructor/logout', data={'csrf_token': self.token(page)}).status_code, 302)
        self.client.set_cookie('cpacc_instructor', cookie)
        self.assertEqual(self.client.get('/instructor').status_code, 302)
        self.login()
        set_instructor(self.store, 'teacher', 'a replacement password')
        self.assertEqual(self.client.get('/instructor').status_code, 302)

    def test_search_filter_attempt_history_csv_and_escaping(self):
        self.record('<script>alert(1)</script>', '=1+1', 79)
        passed = self.record('Alice', 'ID-A', 80)
        self.record('Alice', 'ID-A', 79)
        self.store.start({'name': 'Incomplete', 'studentId': 'ID-I'})
        self.login()
        page = self.client.get('/instructor')
        self.assertIn('3 completed attempts', page.text)
        self.assertNotIn('<script>alert(1)</script>', page.text)
        self.assertIn('&lt;script&gt;', page.text)
        filtered = self.client.get('/instructor?q=id-a&outcome=pass')
        self.assertIn('1 completed attempt', filtered.text)
        self.assertIn(passed['verificationPath'], filtered.text)
        export = self.client.get('/instructor/export.csv?q=Alice')
        rows = list(csv.DictReader(io.StringIO(export.data.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 2)
        self.assertEqual({row['passed'] for row in rows}, {'True', 'False'})
        all_rows = list(csv.DictReader(io.StringIO(self.client.get('/instructor/export.csv').data.decode('utf-8-sig'))))
        self.assertIn("'=1+1", [row['studentId'] for row in all_rows])
        self.assertIn('0 completed attempts', self.client.get('/instructor?q=%25').text)
        self.assertEqual(self.client.get('/instructor?outcome=invalid').status_code, 400)

    def test_pagination_exports_every_page(self):
        for index in range(26):
            self.record(name=f'Student {index}')
        self.login()
        first = self.client.get('/instructor')
        self.assertIn('Page 1 of 2', first.text)
        self.assertEqual(first.text.count('View receipt'), 25)
        self.assertEqual(self.client.get('/instructor?page=2').text.count('View receipt'), 1)
        rows = list(csv.DictReader(io.StringIO(self.client.get('/instructor/export.csv').data.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 26)

    def practice_record(self, quiz_id='domain1Quiz1', student_id='ID-A', name='Alice', passed=False):
        quiz = self.app.extensions['quizzes'][quiz_id]
        attempt = self.store.start({'name': name, 'studentId': student_id}, quiz)
        answers = {key: q['correctAnswers'] for key, q in quiz['questions'].items()} if passed else {}
        return self.store.submit(attempt['attemptId'], answers)

    def csv_rows(self, **filters):
        response = self.client.get('/instructor/export.csv', query_string=filters)
        self.assertEqual(response.status_code, 200)
        return list(csv.DictReader(io.StringIO(response.data.decode('utf-8-sig'))))

    def test_combined_quiz_filters_and_exact_student_history(self):
        passed = self.practice_record(passed=True)
        failed = self.practice_record(name='Alice changed name')
        self.practice_record('domain2Quiz1')
        final = self.record('Alice', 'ID-A', 80)
        self.practice_record(student_id='ID-A-OTHER')
        self.practice_record(student_id='id-a')
        self.login()
        selected = dict(student='ID-A', quiz='domain1Quiz1', category='domain-1', kind='practice', outcome='pass')
        rows = self.csv_rows(**selected)
        self.assertEqual([r['attemptId'] for r in rows], [passed['attemptId']])
        self.assertEqual(rows[0]['quizCategory'], 'domain-1')
        page = self.client.get('/instructor', query_string=selected)
        self.assertIn('Student attempt history', page.text)
        self.assertIn('1 completed attempt', page.text)
        self.assertIn('kind=practice', page.text)
        history = self.csv_rows(student='ID-A')
        self.assertEqual(len(history), 4)
        self.assertEqual({r['quizKind'] for r in history}, {'practice', 'final'})
        self.assertIn(failed['attemptId'], {r['attemptId'] for r in history})
        self.assertIn(final['attemptId'], {r['attemptId'] for r in history})
        self.assertEqual(self.csv_rows(quiz='domain1Quiz1', category='domain-2'), [])
        self.assertEqual(self.csv_rows(student="ID-A' OR 1=1 --"), [])
        for path in ('/instructor', '/instructor/export.csv'):
            self.assertEqual(self.client.get(path, query_string={'kind':'invalid'}).status_code, 400)
        self.client.post('/instructor/logout', data={'csrf_token':self.token(page)})
        self.assertEqual(self.client.get('/instructor?student=ID-A').status_code, 302)

    def test_legacy_and_retired_quiz_reporting_preserves_receipts(self):
        legacy = self.record()
        for key in ('quizId', 'quizTitle', 'quizKind', 'quizCategory'):
            legacy.pop(key, None)
        with self.store.connect() as db:
            db.execute('UPDATE attempts SET receipt=? WHERE id=?', (json.dumps(legacy), legacy['attemptId']))
        retired = self.practice_record()
        retired.update(quizId='retired-quiz', quizTitle='=Retired quiz', quizCategory='retired-category')
        with self.store.connect() as db:
            db.execute('UPDATE attempts SET receipt=? WHERE id=?', (json.dumps(retired), retired['attemptId']))
        self.login()
        rows = self.csv_rows(quiz='cpacc-final', kind='final', category='final')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['quizTitle'], 'CPACC Final Practice Quiz')
        page = self.client.get('/instructor').text
        self.assertIn('value="retired-quiz"', page)
        self.assertIn('value="retired-category"', page)
        self.assertEqual(self.csv_rows(quiz='retired-quiz')[0]['quizTitle'], "'=Retired quiz")
        self.assertEqual(self.store.receipt(legacy['attemptId']), legacy)
        from records import export_csv
        target = Path(self.temp.name) / 'export.csv'
        export_csv(self.store, target)
        with target.open(encoding='utf-8-sig', newline='') as stream:
            exported = list(csv.DictReader(stream))
        self.assertEqual({r['quizId'] for r in exported}, {'cpacc-final', 'retired-quiz'})

    def test_filtered_history_pagination_and_full_export(self):
        for _ in range(26):
            self.practice_record(student_id='A&B + 1')
        self.practice_record('domain2Quiz1', student_id='A&B + 1')
        self.login()
        filters = dict(student='A&B + 1', quiz='domain1Quiz1', kind='practice', category='domain-1', outcome='fail')
        page = self.client.get('/instructor', query_string=filters)
        self.assertIn('Page 1 of 2', page.text)
        self.assertIn('category=domain-1', page.text)
        self.assertIn('student=A%26B+%2B+1', page.text)
        last = self.client.get('/instructor', query_string={**filters, 'page':2})
        self.assertEqual(last.text.count('View receipt'), 1)
        self.assertEqual(len(self.csv_rows(**filters)), 26)

    def test_sqlite_path_and_restart(self):
        record = self.record()
        with patch.dict(os.environ, {'SQLITE_PATH': self.database}):
            restarted = create_app({'TESTING': True})
        self.assertEqual(restarted.extensions['records'].receipt(record['attemptId']), record)
        with self.assertRaises(ValueError):
            create_app({'DATABASE': str(Path(self.temp.name) / '.env')})

    def test_import_keeps_receipts_and_is_repeatable(self):
        legacy = RecordStore(Path(self.temp.name) / 'legacy.sqlite3', self.store.questions)
        attempt = legacy.start({'name': 'Legacy', 'studentId': 'OLD'})
        saved = legacy.submit(attempt['attemptId'], {})
        self.assertEqual(import_records(self.store, legacy.path), 1)
        self.assertEqual(import_records(self.store, legacy.path), 0)
        self.assertEqual(self.store.receipt(saved['attemptId']), saved)
        with legacy.connect() as db:
            db.execute('UPDATE attempts SET receipt=?', (json.dumps({'tampered': True}),))
        with self.assertRaises(ValueError):
            import_records(self.store, legacy.path)
        self.assertEqual(self.store.receipt(saved['attemptId']), saved)

    def test_no_sandbox_routes_and_bad_api_requests(self):
        self.assertEqual(self.client.get('/reset').status_code, 404)
        self.assertEqual(self.client.post('/reset').status_code, 405)
        self.assertEqual(self.client.post('/', data={'statement': 'DELETE FROM attempts'}).status_code, 405)
        self.assertEqual(self.client.post('/api/attempts', json=[], headers={'Origin': 'https://evil.example'}).status_code, 403)
        self.assertEqual(self.client.post('/api/attempts', json=[]).status_code, 400)
        self.assertEqual(self.client.post('/api/attempts', data='invalid', content_type='application/json').status_code, 400)
        self.assertEqual(self.client.post('/api/attempts', data='x'*65000, content_type='application/json').status_code, 413)

    def test_public_origin_behind_hosting_proxy(self):
        public = 'https://deservedly-astounded-treasure.w3spaces.com'
        self.app.config['PUBLIC_ORIGIN'] = public
        body = {'student': {'name': 'Proxy test', 'studentId': 'TEST'}}
        response = self.client.post('/api/attempts', base_url='http://internal-proxy:3000', json=body, headers={'Origin': public})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json['passPercent'], 80)
        submitted = self.client.post('/api/attempts/' + response.json['attemptId'] + '/submit', base_url='http://internal-proxy:3000', json={'answers': {}}, headers={'Origin': public})
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(submitted.json['correct'], 0)
        for origin in ['https://evil.example', public + '.evil.example', 'null']:
            response = self.client.post('/api/attempts', base_url='http://internal-proxy:3000', json=body, headers={'Origin': origin, 'X-Forwarded-Host': 'evil.example'})
            self.assertEqual(response.status_code, 403)

    def test_session_expiration_and_secure_cookie_default(self):
        self.login()
        with self.store.connect() as db:
            db.execute('UPDATE instructor_sessions SET expires=0')
        self.assertEqual(self.client.get('/instructor').status_code, 302)
        hosted = create_app({'DATABASE': self.database, 'TESTING': True})
        response = hosted.test_client().get('/instructor/login', base_url='https://quiz.example')
        cookie = response.headers['Set-Cookie']
        self.assertIn('Secure;', cookie)
        self.assertIn('HttpOnly;', cookie)
        self.assertIn('SameSite=Lax', cookie)

    def test_signin_rate_limit(self):
        with self.store.connect() as db:
            import hashlib, time
            db.execute('INSERT INTO login_limits VALUES (?, ?, ?)', (hashlib.sha256(b'127.0.0.1').hexdigest(), 20, time.time()+300))
        self.assertEqual(self.login().status_code, 429)


if __name__ == '__main__':
    unittest.main()
