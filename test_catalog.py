import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from application import create_app
from catalog import FINAL_ID, validate_bank, load_catalog
from records import ROOT, RecordStore, receipt_page

class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = create_app({'TESTING': True, 'DATABASE': str(Path(self.temp.name) / 'test.db')})
        self.client = self.app.test_client()
        self.store = self.app.extensions['records']
        self.quizzes = self.app.extensions['quizzes']
        self.data = json.loads((ROOT / 'question_banks/domain1Quiz1.json').read_text(encoding='utf-8'))

    def tearDown(self):
        self.temp.cleanup()

    def start(self, quiz_id='domain1Quiz1'):
        return self.client.post('/api/attempts', json={'quizId': quiz_id, 'student': {'name': 'Test', 'studentId': 'TEST'}})

    def submit(self, attempt, answers):
        return self.client.post('/api/attempts/' + attempt['attemptId'] + '/submit', json={'answers': answers})

    def test_catalog_placeholders_and_private_keys(self):
        page = self.client.get('/').text
        for label in ('CPACC Domain 1', 'CPACC Domain 2', 'CPACC Domain 3', 'Other / Assistive Technology', 'JAWS', 'NVDA'):
            self.assertIn(label, page)
        self.assertEqual(page.count('Coming soon.'), 2)
        for quiz_id, count in [('domain1Quiz1', 50), ('domain2Quiz1', 16), (FINAL_ID, 100)]:
            response = self.start(quiz_id)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(len(response.json['questions']), count)
            self.assertEqual(self.client.get('/api/config?quizId=' + quiz_id).json['quizVersion'], response.json['quizVersion'])
            self.assertNotIn('correctAnswers', response.text)
            self.assertNotIn('correctChoice', response.text)
            self.assertNotIn('explanation', response.text)
            self.assertNotIn('Correct answer:', self.client.get('/quizzes/' + quiz_id).text)
        for quiz_id in ('domain-3', 'other-at', 'missing', None, [], {}):
            self.assertEqual(self.start(quiz_id).status_code, 404)
        for path in ('/question_banks/domain1Quiz1.json', '/domain1Quiz1.json', '/domain2Quiz1.json', '/json-practice/domain1Quiz1.json', '/quiz_catalog.json'):
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get('/CPACC_Quiz_Accessible-3.html').status_code, 200)

    def test_flat_hosting_package_loads_identical_banks(self):
        root = Path(self.temp.name)
        (root / 'quiz_catalog.json').write_bytes((ROOT / 'quiz_catalog.json').read_bytes())
        for source in (ROOT / 'question_banks').glob('*.json'):
            (root / source.name).write_bytes(source.read_bytes())
        # Empty folders created in W3 must not hide the uploaded root files.
        (root / 'question_banks').mkdir()
        loaded = load_catalog(root, self.quizzes[FINAL_ID]['questions'])
        self.assertEqual(loaded, self.quizzes)

    def test_practice_boundaries_and_immutable_retry(self):
        bank = self.quizzes['domain1Quiz1']['questions']
        for score in (0, 39, 40, 50):
            attempt = self.start().json
            answers = {key: q['correctAnswers'] for key, q in list(bank.items())[:score]}
            saved = self.submit(attempt, answers).json
            self.assertEqual(saved['correct'], score)
            self.assertEqual(saved['passed'], score >= 40)
            self.assertEqual(saved['unanswered'], 50 - score)
            self.assertEqual(saved['quizId'], 'domain1Quiz1')
            self.assertEqual(saved['quizKind'], 'practice')
            self.assertEqual(saved['quizVersion'], attempt['quizVersion'])
            self.assertEqual(len(saved['review']), 50)
            self.assertEqual(self.submit(attempt, {}).json, saved)
            self.assertEqual(self.client.get(saved['verificationPath'] + '.json').json, saved)
            self.assertIn('Domain 1 Practice Quiz', receipt_page(saved))

    def test_multiple_answers_exact_set_and_validation(self):
        bank = self.quizzes['domain1Quiz1']['questions']
        key, q = next((k, q) for k, q in bank.items() if q['questionType'] == 'multi')
        wrong = next(c for c in q['choices'] if c not in q['correctAnswers'])
        for selected, score in [(q['correctAnswers'][::-1], 1), (q['correctAnswers'][:-1], 0), (q['correctAnswers'] + [wrong], 0), ([], 0)]:
            self.assertEqual(self.submit(self.start().json, {key: selected}).json['correct'], score)
        for invalid in [q['correctAnswers'] * 2, ['Z'], 'A', [True], {}, 1]:
            self.assertEqual(self.submit(self.start().json, {key: invalid}).status_code, 400)
        single = next(k for k, q in bank.items() if q['questionType'] == 'single')
        self.assertEqual(self.submit(self.start().json, {single: ['A', 'B']}).status_code, 400)
        self.assertEqual(self.submit(self.start().json, {'q0': 'q0_opt0'}).status_code, 400)

    def test_snapshot_survives_catalog_changes_and_restart(self):
        attempt = self.start().json
        bank = copy.deepcopy(self.quizzes['domain1Quiz1']['questions'])
        self.quizzes['domain1Quiz1']['questions'].clear()
        self.quizzes['domain1Quiz1']['title'] = 'Changed title'
        reopened = RecordStore(self.store.path, {}, 95)
        saved = reopened.submit(attempt['attemptId'], {k: q['correctAnswers'] for k, q in bank.items()})
        self.assertEqual(saved['quizTitle'], 'Domain 1 Practice Quiz')
        self.assertEqual(saved['passPercent'], 80)
        self.assertEqual(saved['quizVersion'], attempt['quizVersion'])
        self.assertEqual(saved['correct'], 50)

    def test_old_attempt_and_receipt_compatibility(self):
        legacy = self.store.start({'name': 'Legacy', 'studentId': 'OLD'})
        final = self.quizzes[FINAL_ID]['questions']
        answers = {k: q['correctChoice'] for k, q in list(final.items())[:80]}
        saved = self.submit(legacy, answers).json
        self.assertTrue(saved['passed'])
        self.assertEqual(saved['quizVersion'], self.store.version)
        old_record = dict(saved)
        for key in ('quizId', 'quizKind', 'quizCategory'):
            old_record.pop(key)
        with self.store.connect() as db:
            db.execute('UPDATE attempts SET receipt=? WHERE id=?', (json.dumps(old_record), legacy['attemptId']))
        self.assertEqual(self.submit(legacy, {}).json, old_record)
        self.assertEqual(self.client.get(saved['verificationPath']).status_code, 200)
        modern = self.start(FINAL_ID).json
        self.assertTrue(self.submit(modern, answers).json['passed'])
        self.assertNotIn('review', self.submit(modern, {}).json)

    def test_bad_banks_are_rejected(self):
        mutations = [
            lambda d: d.update(questionCount=0),
            lambda d: d.update(questions=[], questionCount=0),
            lambda d: d['questions'][1].update(id=d['questions'][0]['id']),
            lambda d: d['questions'][0]['choices'][1].update(id='A'),
            lambda d: d['questions'][0].update(correctAnswers=['Z']),
            lambda d: d['questions'][0].update(correctAnswers=['B', 'B']),
            lambda d: d['questions'][0].update(correctAnswers=['A', 'B']),
            lambda d: d['questions'][0].update(questionType='essay'),
            lambda d: d['questions'][0].update(question=''),
            lambda d: d['questions'][0].update(id='../escape'),
        ]
        for mutate in mutations:
            data = copy.deepcopy(self.data)
            mutate(data)
            with self.assertRaises(ValueError):
                validate_bank(data)
        pattern = json.loads((ROOT / 'json-practice/domain1Quiz1.schema.json').read_text())['properties']['questions']['items']['properties']['id']['pattern']
        self.assertIsNotNone(re.fullmatch(pattern, 'd1q001'))

if __name__ == '__main__':
    unittest.main()

