import csv
import json
from pathlib import Path
import tempfile
import unittest

import server


class RecordsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'results.sqlite3'
        self.bank = server.QuestionParser(server.QUIZ.read_text(encoding='utf-8')).questions
        self.store = server.RecordStore(self.path, self.bank)

    def tearDown(self):
        self.temp.cleanup()

    def start(self, **student):
        return self.store.start(student or {'name': 'Test Student', 'studentId': 'TEST-001'})['attemptId']

    def answers(self, count):
        return {key: question['correctChoice'] for key, question in list(self.bank.items())[:count]}

    def test_boundary_and_unanswered(self):
        self.assertEqual(len(self.bank), 100)
        for score, passed in [(0, False), (79, False), (80, True), (100, True)]:
            record = self.store.submit(self.start(), self.answers(score))
            self.assertEqual((record['correct'], record['passed'], record['unanswered']), (score, passed, 100 - score))
            self.assertEqual(sum(d['correct'] for d in record['domains']), score)

    def test_repeat_and_restart_are_immutable(self):
        attempt = self.start()
        record = self.store.submit(attempt, self.answers(80))
        reopened = server.RecordStore(self.path, self.bank, 90)
        self.assertEqual(reopened.submit(attempt, self.answers(100)), record)
        self.assertEqual(reopened.receipt(attempt), record)

    def test_snapshots_key_and_threshold_at_start(self):
        attempt = self.start()
        changed = server.RecordStore(self.path, {}, 95)
        self.assertTrue(changed.submit(attempt, self.answers(80))['passed'])

    def test_wrong_short_answer_is_incorrect(self):
        # Original substring grading incorrectly accepted 5% when the answer was 15%.
        record = self.store.submit(self.start(), {'q3': 'q3_opt3'})
        self.assertEqual(record['correct'], 0)

    def test_validation(self):
        for student in [{}, {'name': ' ', 'studentId': 'ID'}, {'name': 'x'*151, 'studentId': 'ID'}]:
            with self.assertRaises(ValueError):
                self.store.start(student)
        for answers in [[], {'unknown': None}, {'q0': 'q1_opt0'}, {'q0': []}]:
            with self.assertRaises(ValueError):
                self.store.submit(self.start(), answers)
        with self.assertRaises(KeyError):
            self.store.receipt('unknown')

    def test_legacy_import_preserves_original_records(self):
        from records import import_records
        legacy = server.RecordStore(Path(self.temp.name) / 'legacy.sqlite3', self.bank)
        attempt = legacy.start({'name': 'Legacy student', 'studentId': 'OLD-1'})
        saved = legacy.submit(attempt['attemptId'], self.answers(80))
        self.assertEqual(import_records(self.store, legacy.path), 1)
        self.assertEqual(import_records(self.store, legacy.path), 0)
        self.assertEqual(self.store.receipt(saved['attemptId']), saved)
        with legacy.connect() as db:
            db.execute('UPDATE attempts SET receipt=?', (json.dumps({'changed': True}),))
        with self.assertRaises(ValueError):
            import_records(self.store, legacy.path)
        self.assertEqual(self.store.receipt(saved['attemptId']), saved)

    def test_receipt_escaping_and_csv(self):
        attempt = self.start(name='<script>alert(1)</script>', studentId='=1+1')
        record = self.store.submit(attempt, {})
        page = server.receipt_page(record)
        self.assertNotIn('<script>', page)
        self.assertIn('&lt;script&gt;', page)
        target = Path(self.temp.name) / 'records.csv'
        server.export_csv(self.store, target)
        with target.open(encoding='utf-8-sig', newline='') as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['studentId'], "'=1+1")

    def test_http_workflow_and_private_files(self):
        from application import create_app
        app = create_app({'DATABASE': str(self.path), 'TESTING': True})
        client = app.test_client()
        self.assertNotIn(b'Correct answer:', client.get('/').data)
        for path in ['/server.py', '/records.py', '/template/routes.py', '/w3s-dynamic-storage/database.db', '/data/results.sqlite3', '/../server.py']:
            self.assertEqual(client.get(path).status_code, 404)
        attempt = client.post('/api/attempts', json={'student': {'name': 'HTTP Student', 'studentId': '123'}}).json
        response = client.post(f"/api/attempts/{attempt['attemptId']}/submit", json={'answers': self.answers(80), 'score': 100})
        self.assertEqual(response.status_code, 200)
        record = response.json
        self.assertEqual(record['correct'], 80)
        self.assertEqual(client.get(record['verificationPath'] + '.json').json, record)
        self.assertIn(b'PASS', client.get(record['verificationPath']).data)


if __name__ == '__main__':
    unittest.main()
