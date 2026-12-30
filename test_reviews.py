from html import unescape
import json
from pathlib import Path
import re
import tempfile
import unittest

from application import create_app, set_instructor
from drafts import DraftConflict, get_draft, parse_import, save_draft, save_question, save_review


class DraftReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = dict(DATABASE=str(Path(temp.name) / 'test.db'), TESTING=True, SESSION_COOKIE_SECURE=False)
        self.app = create_app(self.config)
        self.store = self.app.extensions['records']
        self.client = self.app.test_client()
        questions = [dict(id=qid, question=f'Prompt for {qid}', domain='Domain 3', sourceSheet='Test',
                          choices=[dict(id='A', text='First choice'), dict(id='B', text='Second choice')],
                          correctAnswers=['B'], questionType='single', explanation='Explanation')
                     for qid in ('first', 'second', 'third')]
        questions[0]['status'] = 'approved'  # File metadata must never count as instructor approval.
        questions[2].update(questionType='multi', correctAnswers=['A', 'B'])
        raw = json.dumps(dict(quizId='private-review', domain='Domain 3', sourceFile='test.json',
                              questionCount=3, questions=questions)).encode()
        self.source = parse_import(raw, 'Review practice', 'domain-3', 'practice')
        with self.store.connect() as db:
            self.id = save_draft(db, self.source)
        self.path = '/instructor/drafts/' + self.id
        set_instructor(self.store, 'teacher', 'temporary test password')
        token = self.token(self.client.get('/instructor/login'))
        self.client.post('/instructor/login', data=dict(csrf_token=token, username='teacher',
                                                        password='temporary test password'))
        self.form = dict(csrf_token=self.token(self.client.get(self.path)), revision='0',
                         review_revision='0', status='approved')

    @staticmethod
    def token(page):
        return re.search(r'name="csrf_token" value="([^"]+)"', page.text)[1]

    def current(self):
        with self.store.connect() as db:
            return get_draft(db, self.id)

    def review(self, qid='first', **fields):
        return self.client.post(f'{self.path}/questions/{qid}/review', data={**self.form, **fields})

    def test_review_progress_and_filters(self):
        self.assertNotIn('Prompt for', self.client.get(self.path + '?filter=approved').text)
        self.assertEqual(self.review().status_code, 303)
        result = self.review('second', status='flagged', filter='unapproved')
        self.assertEqual(result.status_code, 303)
        self.assertIn('filter=unapproved', result.location)
        for selected, expected in [('all', ['first', 'second', 'third']), ('pending', ['third']),
                                   ('flagged', ['second']), ('approved', ['first']),
                                   ('unapproved', ['second', 'third'])]:
            with self.subTest(selected=selected):
                page = self.client.get(self.path + '?filter=' + selected)
                self.assertEqual(page.status_code, 200)
                self.assertIn('1 of 3 approved', page.text)
                summaries = re.findall(r'<summary\b[^>]*>(.*?)</summary>', page.text, re.S)
                self.assertEqual(len(summaries), len(expected))
                for qid, summary in zip(expected, summaries):
                    number = ('first', 'second', 'third').index(qid) + 1
                    self.assertIn(f'Question {number}', summary)
                    self.assertIn(f'Prompt for {qid}', summary)
                    self.assertIn(('approved', 'flagged', 'pending')[number - 1], summary.lower())

    def test_filtered_return_keeps_a_target_even_when_no_matches_remain(self):
        for qid, remaining, next_number in [('first', 2, 2), ('second', 1, 3), ('third', 0, None)]:
            result = self.review(qid, filter='pending')
            self.assertEqual(result.status_code, 303)
            self.assertIn('filter=pending', result.location)
            target = result.location.split('#')[1]
            page = self.client.get(result.location)
            self.assertEqual(page.text.count(f'id="{target}"'), 1)
            self.assertIn('Review saved', page.text)
            self.assertEqual(page.text.count('<summary'), remaining)
            if remaining:
                self.assertIn(f'Continuing at question {next_number}', page.text)
            else:
                self.assertIn('No questions match', page.text)

    def test_multiple_answers_and_unfiltered_return_to_open_question(self):
        page = self.client.get(self.path)
        self.assertIn('0 of 3 approved', page.text)
        third = page.text.split('id="question-third"')[1].split('</details>')[0]
        self.assertIn('Proposed correct answer A', third)
        self.assertIn('Proposed correct answer B', third)
        self.assertIn('Approve correct answers', third)
        result = self.review('third')
        page = self.client.get(result.location)
        target = result.location.split('#')[1]
        self.assertIn(f'id="{target}"', page.text)
        self.assertLess(page.text.index(f'id="{target}"'), page.text.index('id="question-third"'))
        self.assertRegex(page.text, r'<details[^>]*id="question-third"[^>]*\bopen\b')
        self.assertIn('Approved correct answer A', page.text)
        self.assertIn('Approved correct answer B', page.text)
        self.assertIn('name="review_revision" value="1"', page.text)

    def test_approving_every_question_keeps_draft_private_and_grades_unchanged(self):
        attempt = self.store.start({'name': 'Test', 'studentId': 'TEST'})
        receipt = self.store.submit(attempt['attemptId'], {})
        for qid in ('first', 'second', 'third'):
            self.assertEqual(self.review(qid).status_code, 303)
        draft = self.current()
        self.assertEqual(draft['bank'], self.source['bank'])
        self.assertEqual(draft['revision'], 0)
        for qid in ('first', 'second', 'third'):
            self.assertEqual(draft['reviews'][qid]['status'], 'approved')
            self.assertTrue(draft['reviews'][qid]['reviewed'])
        restarted = create_app(self.config)
        store = restarted.extensions['records']
        with store.connect() as db:
            self.assertEqual(save_draft(db, self.source), self.id)
            self.assertEqual(get_draft(db, self.id), draft)
            other = save_draft(db, dict(self.source, title='Another draft'))
            self.assertFalse(get_draft(db, other)['reviews'])
        self.assertEqual(store.receipt(attempt['attemptId']), receipt)
        public = restarted.test_client()
        self.assertEqual(public.get('/api/config').json['passPercent'], 80)
        self.assertEqual(public.get('/api/config?quizId=private-review').status_code, 404)
        self.assertNotIn('Review practice', public.get('/').text)

    def test_review_requires_instructor_csrf_valid_input_and_real_question(self):
        before = self.current()
        url = self.path + '/questions/first/review'
        self.assertEqual(self.app.test_client().post(url, data=self.form).status_code, 302)
        self.assertEqual(self.client.get(url).status_code, 405)
        for changes in [dict(csrf_token='bad'), dict(status='publish'), dict(status=''),
                        dict(revision='bad'), dict(review_revision='bad')]:
            with self.subTest(changes=changes):
                self.assertEqual(self.review(**changes).status_code, 400)
        self.assertEqual(self.review('unknown').status_code, 404)
        self.assertEqual(self.client.post('/instructor/drafts/missing/questions/first/review',
                                          data=self.form).status_code, 404)
        self.assertEqual(self.current(), before)

    def test_stale_decisions_cannot_reverse_later_reviews(self):
        self.assertEqual(self.review().status_code, 303)
        stale = self.review(status='flagged', filter='approved')
        self.assertEqual(stale.status_code, 409)
        back = unescape(re.search(r'href="([^"]+)">Return to the latest draft', stale.text)[1])
        self.assertIn('filter=approved', back)
        self.assertIn('Approved correct answer B', self.client.get(back).text)
        self.assertEqual(self.review(status='pending', review_revision='1').status_code, 303)
        self.assertEqual(self.review().status_code, 409)
        self.assertEqual(self.current()['reviews']['first']['status'], 'pending')
        self.assertEqual(self.review(status='flagged', review_revision='2').status_code, 303)
        self.assertEqual(self.current()['reviews']['first']['status'], 'flagged')

    def test_unchanged_save_and_new_question_preserve_existing_review(self):
        with self.store.connect() as db:
            save_review(db, self.id, 'first', 'approved', 0, 0)
        before = self.current()
        question = before['bank']['questions'][0]
        with self.store.connect() as db:
            revision = save_question(db, self.id, question, 0)
        with self.store.connect() as db:
            save_question(db, self.id, dict(question, id='fourth', question='New prompt'), revision, new=True)
        self.assertEqual(self.current()['reviews'], before['reviews'])
        pending = self.client.get(self.path + '?filter=pending').text
        self.assertIn('New prompt', pending)
        self.assertNotIn('Prompt for first', pending)

    def test_changed_content_resets_only_its_own_approval(self):
        for qid in ('first', 'second'):
            with self.store.connect() as db:
                save_review(db, self.id, qid, 'approved', 0, 0)
        before = self.current()
        question = before['bank']['questions'][0]
        with self.assertRaises(ValueError), self.store.connect() as db:
            save_question(db, self.id, dict(question, correctAnswers=[]), 0)
        self.assertEqual(self.current(), before)
        with self.store.connect() as db:
            save_question(db, self.id, dict(question, explanation='Revised explanation'), 0)
        after = self.current()
        self.assertEqual(after['reviews']['first']['status'], 'pending')
        self.assertEqual(after['reviews']['second'], before['reviews']['second'])
        with self.assertRaises(DraftConflict), self.store.connect() as db:
            save_review(db, self.id, 'third', 'approved', 0, 0)
        self.assertEqual(self.review('third').status_code, 409)
        self.assertEqual(self.current(), after)


if __name__ == '__main__':
    unittest.main()
