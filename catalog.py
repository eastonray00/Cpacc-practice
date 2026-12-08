"""Validated, server-owned quiz catalog. Answer keys never enter public payloads."""
import hashlib
import json
import re
from pathlib import Path

FINAL_ID = 'cpacc-final'
CATEGORIES = [
    {'id': 'domain-1', 'title': 'CPACC Domain 1'},
    {'id': 'domain-2', 'title': 'CPACC Domain 2'},
    {'id': 'domain-3', 'title': 'CPACC Domain 3'},
    {'id': 'other-at', 'title': 'Other / Assistive Technology',
     'description': 'Future quizzes on JAWS, NVDA, and other assistive technology topics.'},
    {'id': 'final', 'title': 'Final practice quiz'},
]

def text(value, label, maximum=10000):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f'{label} must be nonempty text of at most {maximum} characters.')
    return value

def validate_bank(data):
    if not isinstance(data, dict):
        raise ValueError('Quiz data must be an object.')
    for field in ('quizId', 'domain', 'sourceFile'):
        text(data.get(field), field, 200)
    items = data.get('questions')
    if not isinstance(items, list) or not 1 <= len(items) <= 500:
        raise ValueError('A quiz bank must contain 1 to 500 questions.')
    if type(data.get('questionCount')) is not int or data['questionCount'] != len(items):
        raise ValueError('questionCount must match the number of questions.')
    bank = {}
    for q in items:
        if not isinstance(q, dict):
            raise ValueError('Each question must be an object.')
        qid = text(q.get('id'), 'Question ID', 100)
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', qid) or qid in bank:
            raise ValueError(f'Question ID must be unique and use letters, numbers, hyphens, or underscores: {qid}')
        text(q.get('sourceSheet'), f'{qid}: sourceSheet', 200)
        choices = q.get('choices')
        if not isinstance(choices, list) or not 2 <= len(choices) <= 5:
            raise ValueError(f'{qid}: provide 2 to 5 choices.')
        options = {}
        for choice in choices:
            if not isinstance(choice, dict) or choice.get('id') not in ('A', 'B', 'C', 'D', 'E'):
                raise ValueError(f'{qid}: invalid choice ID.')
            if choice['id'] in options:
                raise ValueError(f'{qid}: duplicate choice ID.')
            options[choice['id']] = text(choice.get('text'), f'{qid}: choice text')
        answers = q.get('correctAnswers')
        if answers == []:
            raise ValueError(f'{qid}: mark at least one correct answer.')
        if (not isinstance(answers, list) or not answers or
                any(not isinstance(a, str) or a not in options for a in answers) or
                len(answers) != len(set(answers))):
            raise ValueError(f'{qid}: correct answers must name distinct existing choices. Uncheck any correct-answer box whose choice is blank.')
        kind = q.get('questionType')
        if kind not in ('single', 'multi'):
            raise ValueError(f'{qid}: choose single answer or select all that apply.')
        if kind == 'single' and len(answers) != 1:
            raise ValueError(f'{qid}: for a single-answer question, mark exactly one correct answer.')
        explanation = q.get('explanation')
        if not isinstance(explanation, str) or len(explanation) > 10000:
            raise ValueError(f'{qid}: explanation must be text of at most 10000 characters.')
        bank[qid] = {'id': qid, 'domain': text(q.get('domain'), f'{qid}: domain', 200),
                     'prompt': text(q.get('question'), f'{qid}: question'),
                     'choices': options, 'correctAnswers': answers,
                     'questionType': kind, 'explanation': explanation}
    return bank

def version(quiz):
    return hashlib.sha256(json.dumps(quiz, sort_keys=True).encode()).hexdigest()[:16]

def public_questions(bank):
    return [{'id': q['id'], 'domain': q['domain'], 'question': q['prompt'],
             'questionType': q.get('questionType', 'single'),
             'answerFormat': 'array' if 'correctAnswers' in q else 'legacy',
             'choices': [{'id': cid, 'text': label} for cid, label in q['choices'].items()]}
            for q in bank.values()]

def load_catalog(root, final_questions):
    root = Path(root)
    final = {'id': FINAL_ID, 'title': 'CPACC Final Practice Quiz',
             'category': 'final', 'kind': 'final', 'questions': final_questions}
    quizzes = {FINAL_ID: final}
    specs = json.loads((root / 'quiz_catalog.json').read_text(encoding='utf-8'))
    for spec in specs:
        qid = text(spec.get('id'), 'Quiz ID', 100)
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', qid) or qid in quizzes:
            raise ValueError('Quiz IDs must be unique URL-safe identifiers.')
        if spec.get('category') not in {c['id'] for c in CATEGORIES} or spec.get('kind') not in ('practice', 'final'):
            raise ValueError(f'{qid}: invalid category or quiz designation.')
        name = text(spec.get('file'), 'Question bank filename', 200)
        if Path(name).name != name or not name.endswith('.json'):
            raise ValueError('Question banks must be plain JSON filenames.')
        bank_path = root / 'question_banks' / name
        if not bank_path.is_file():
            # W3's upload package keeps banks at the root to avoid folder operations.
            bank_path = root / name
        data = json.loads(bank_path.read_text(encoding='utf-8-sig'))
        bank = validate_bank(data)
        if data['quizId'] != qid:
            raise ValueError(f'{qid}: quizId does not match the catalog.')
        quizzes[qid] = {'id': qid, 'title': text(spec.get('title'), 'Quiz title', 200),
                        'category': spec['category'], 'kind': spec['kind'], 'questions': bank}
    return quizzes

