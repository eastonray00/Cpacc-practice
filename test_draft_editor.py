import copy
import io
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest

from application import create_app, set_instructor
from drafts import get_draft, initialize_drafts, parse_import, save_draft, save_question
from records import ROOT


class DraftEditorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config = dict(DATABASE=str(Path(self.temp.name) / 'test.db'), TESTING=True, SESSION_COOKIE_SECURE=False)
        self.app = create_app(self.config)
        self.store = self.app.extensions['records']
        self.client = self.app.test_client()
        self.raw = (ROOT / 'import_candidates/domain3Quiz1.json').read_bytes()
        self.bank = json.loads(self.raw)
        self.imported = parse_import(self.raw, 'Domain 3 review', 'domain-3', 'practice')
        with self.store.connect() as db:
            self.id = save_draft(db, self.imported)
        self.detail = '/instructor/drafts/' + self.id
        self.edit = self.detail + '/questions/d3q001/edit'
        self.add = self.detail + '/questions/new'
        set_instructor(self.store, 'teacher', 'temporary test password')
        page = self.client.get('/instructor/login')
        self.client.post('/instructor/login', data=dict(csrf_token=self.token(page), username='teacher', password='temporary test password'))

    def tearDown(self):
        self.temp.cleanup()

    def token(self, page):
        return re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]

    def data(self, path=None):
        page = self.client.get(path or self.edit)
        q = self.bank['questions'][0]
        values = dict(csrf_token=self.token(page), revision=re.search(r'name="revision" value="(\d+)"', page.text)[1],
                      question=q['question'], domain=q['domain'], questionType=q['questionType'],
                      explanation=q['explanation'], correctAnswers=q['correctAnswers'])
        values.update({'choice_' + c['id']: c['text'] for c in q['choices']})
        return values

    def current(self):
        with self.store.connect() as db:
            return get_draft(db, self.id)

    def test_edit_preserves_source_import_retakes_and_public_catalog(self):
        attempt = self.store.start({'name': 'Test', 'studentId': 'TEST'})
        receipt = self.store.submit(attempt['attemptId'], {})
        catalog = copy.deepcopy(self.app.extensions['quizzes'])
        data = self.data()
        data.update(question='Revised question?', explanation='Checked explanation', correctAnswers=['A'])
        response = self.client.post(self.edit, data=data)
        self.assertEqual(response.status_code, 303)
        draft = self.current()
        self.assertEqual(draft['revision'], 1)
        self.assertEqual(draft['bank']['questions'][0]['correctAnswers'], ['A'])
        self.assertEqual(draft['bank']['questions'][1:], self.bank['questions'][1:])
        with self.store.connect() as db:
            self.assertEqual(json.loads(db.execute('SELECT bank FROM quiz_drafts WHERE id=?', (self.id,)).fetchone()[0]), self.bank)
        self.assertEqual(self.store.receipt(attempt['attemptId']), receipt)
        self.assertEqual(self.app.extensions['quizzes'], catalog)
        self.assertEqual(self.client.get('/api/config').json['passPercent'], 80)
        self.assertEqual(self.client.get('/api/config?quizId=domain3Quiz1').status_code, 404)
        page = self.client.get(response.location)
        self.assertIn('Question saved', page.text)
        self.assertIn('Revised question?', page.text)
        # Re-import through the original upload interface never resets edited content.
        upload = self.client.post('/instructor/drafts/import', data=dict(
            csrf_token=self.token(self.client.get('/instructor/drafts/import')),
            title='Domain 3 review', category='domain-3', kind='practice', bank=(io.BytesIO(self.raw), 'bank.json')))
        self.assertEqual(upload.location, self.detail)
        self.assertEqual(self.current(), draft)
        restarted = create_app(self.config)
        with restarted.extensions['records'].connect() as db:
            self.assertEqual(get_draft(db, self.id), draft)

    def test_browser_line_endings_keep_approval_until_real_edit(self):
        data = self.data()
        reviewed = self.client.post(self.detail + '/questions/d3q001/review', data=dict(
            csrf_token=data['csrf_token'], status='approved', revision=0, review_revision=0))
        self.assertEqual(reviewed.status_code, 303)
        approved = self.client.get(reviewed.location).text.split('id="question-d3q001"')[1].split('</details>')[0]
        self.assertNotIn('instructor approval is pending', approved)
        self.assertIn('Approved correct answer B', approved)
        data['explanation'] = data['explanation'].replace('\n', '\r\n')
        self.assertEqual(self.client.post(self.edit, data=data).status_code, 303)
        unchanged = self.current()
        self.assertEqual(unchanged['reviews']['d3q001']['status'], 'approved')
        self.assertEqual(unchanged['bank'], self.bank)
        data.update(revision=unchanged['revision'], explanation='Revised explanation')
        response = self.client.post(self.edit + '?filter=approved', data=data)
        self.assertEqual(response.status_code, 303)
        self.assertIn('filter=approved', response.location)
        self.assertEqual(self.current()['reviews']['d3q001']['status'], 'pending')

    def test_stale_forms_and_retries_do_not_overwrite(self):
        first, stale = self.data(), self.data()
        first['explanation'] = 'First saved edit'
        self.assertEqual(self.client.post(self.edit, data=first).status_code, 303)
        stale['explanation'] = 'Unsaved second edit'
        response = self.client.post(self.edit, data=stale)
        self.assertEqual(response.status_code, 409)
        self.assertIn('Unsaved second edit', response.text)
        self.assertIn('changed in another window', response.text)
        self.assertEqual(self.current()['bank']['questions'][0]['explanation'], 'First saved edit')
        self.assertEqual(self.client.post(self.edit, data=first).status_code, 409)

    def test_invalid_edits_preserve_text_and_saved_bank(self):
        original = self.current()
        for changes in [dict(correctAnswers=[]), dict(correctAnswers=['A', 'B']),
                        dict(choice_B='', correctAnswers=['B']), dict(question=''),
                        dict(choice_A='', choice_B='', choice_C=''), dict(questionType='unknown')]:
            data = self.data()
            data.update(changes, explanation='Keep my unsaved text')
            response = self.client.post(self.edit, data=data)
            self.assertEqual(response.status_code, 400)
            self.assertIn('Keep my unsaved text', response.text)
            self.assertEqual(self.current(), original)
        data = self.data()
        data.update(revision='bad')
        self.assertEqual(self.client.post(self.edit, data=data).status_code, 400)

    def test_add_multi_true_false_and_choice_removal(self):
        data = self.data(self.add)
        data.update(question='Choose both.', questionType='multi', correctAnswers=['A', 'B'], choice_C='', choice_D='')
        response = self.client.post(self.add, data=data)
        self.assertEqual(response.status_code, 303)
        current = self.current()
        self.assertEqual(current['bank']['questionCount'], 22)
        added = current['bank']['questions'][-1]
        self.assertEqual(added['sourceSheet'], 'Instructor editor')
        self.assertEqual(added['correctAnswers'], ['A', 'B'])
        self.assertEqual(self.client.post(self.add, data=data).status_code, 409)
        edit_added = self.detail + '/questions/' + added['id'] + '/edit'
        data = self.data(edit_added)
        data.update(question='True or false?', questionType='single', correctAnswers=['B'],
                    choice_A='True', choice_B='False', choice_C='', choice_D='')
        self.assertEqual(self.client.post(edit_added, data=data).status_code, 303)
        self.assertEqual(len(self.current()['bank']['questions'][-1]['choices']), 2)
        self.assertIn('22 questions', self.client.get('/instructor/drafts').text)

    def test_auth_csrf_escaping_and_missing_question(self):
        anonymous = self.app.test_client()
        for path in [self.edit, self.add]:
            self.assertEqual(anonymous.get(path).status_code, 302)
            self.assertEqual(anonymous.post(path).status_code, 302)
        data = self.data()
        data['csrf_token'] = 'wrong'
        self.assertEqual(self.client.post(self.edit, data=data).status_code, 400)
        self.assertEqual(self.current()['revision'], 0)
        self.assertEqual(self.client.get(self.detail + '/questions/missing/edit').status_code, 404)
        data = self.data()
        data['question'] = '<script>alert(1)</script>'
        self.assertEqual(self.client.post(self.edit, data=data).status_code, 303)
        for path in [self.edit, self.detail]:
            page = self.client.get(path)
            self.assertNotIn('<script>', page.text)
            self.assertIn('&lt;script&gt;', page.text)

    def test_storage_works_without_editor_or_flask_and_migrates_old_drafts(self):
        # Original table layout from chunk 1; no HTTP request context is used.
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE quiz_drafts (id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE, title TEXT, category TEXT, kind TEXT, bank TEXT, created TEXT)')
            id = save_draft(db, self.imported)
            db.commit()
            initialize_drafts(db)
            original = get_draft(db, id)
            q = copy.deepcopy(original['bank']['questions'][0])
            q['explanation'] = 'Storage-only change'
            save_question(db, id, q, 0)
            self.assertEqual(get_draft(db, id)['revision'], 1)
            self.assertEqual(save_draft(db, self.imported), id)
            self.assertEqual(json.loads(db.execute('SELECT bank FROM quiz_drafts').fetchone()[0]), self.bank)


if __name__ == '__main__':
    unittest.main()
