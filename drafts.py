"""Private draft storage shared by import and editing; independent of HTTP forms.

Original imports remain immutable. Edits and review decisions live separately
and never enter the student catalog. Re-importing a source reopens its draft.
"""
import hashlib
import json
import re
import secrets
from datetime import datetime, timezone

from catalog import CATEGORIES, text, validate_bank

MAX_UPLOAD_BYTES = 1024 * 1024


def initialize_drafts(db):
    db.execute('''CREATE TABLE IF NOT EXISTS quiz_drafts (
        id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL, category TEXT NOT NULL, kind TEXT NOT NULL,
        bank TEXT NOT NULL, created TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS quiz_draft_edits (
        draft_id TEXT PRIMARY KEY REFERENCES quiz_drafts(id),
        bank TEXT NOT NULL, revision INTEGER NOT NULL, updated TEXT NOT NULL
    )''')
    db.execute('''CREATE TABLE IF NOT EXISTS quiz_question_reviews (
        draft_id TEXT NOT NULL REFERENCES quiz_drafts(id),
        question_id TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('approved', 'flagged', 'pending')),
        revision INTEGER NOT NULL, reviewed TEXT NOT NULL,
        PRIMARY KEY (draft_id, question_id)
    )''')


class DraftConflict(ValueError):
    """An editor tried to save over a more recent revision."""


def get_draft(db, draft_id):
    # Read the content and its reviews from the same snapshot, even when a
    # different instructor saves an edit between queries.
    db.execute('SAVEPOINT read_draft')
    try:
        row = db.execute('''SELECT d.id, d.title, d.category, d.kind,
            coalesce(e.bank, d.bank), d.created, coalesce(e.revision, 0), e.updated
            FROM quiz_drafts d LEFT JOIN quiz_draft_edits e ON e.draft_id=d.id
            WHERE d.id=?''', (draft_id,)).fetchone()
        reviews = db.execute('''SELECT question_id, status, revision, reviewed
            FROM quiz_question_reviews WHERE draft_id=?''', (draft_id,)).fetchall()
    finally:
        db.execute('RELEASE read_draft')
    if row is None:
        raise KeyError('Draft not found.')
    draft = dict(zip(('id', 'title', 'category', 'kind', 'bank', 'created', 'revision', 'updated'), row))
    draft['bank'] = json.loads(draft['bank'])
    # A question without a review row is pending at revision zero.
    draft['reviews'] = {qid: dict(status=status, revision=revision, reviewed=reviewed)
                        for qid, status, revision, reviewed in reviews}
    return draft


def save_review(db, draft_id, question_id, status, expected_revision, expected_review_revision):
    """Review the displayed question only if both content and decision are current."""
    if status not in ('approved', 'flagged', 'pending'):
        raise ValueError('Choose a valid review status.')
    db.execute('BEGIN IMMEDIATE')
    draft = get_draft(db, draft_id)
    if not any(q['id'] == question_id for q in draft['bank']['questions']):
        raise KeyError('Question not found.')
    revision = draft['reviews'].get(question_id, {}).get('revision', 0)
    if (type(expected_revision) is not int or expected_revision != draft['revision'] or
            type(expected_review_revision) is not int or expected_review_revision != revision):
        raise DraftConflict('This draft or review changed in another window. Reopen the question before reviewing it again.')
    db.execute('''INSERT INTO quiz_question_reviews (draft_id, question_id, status, revision, reviewed)
        VALUES (?, ?, ?, ?, ?) ON CONFLICT(draft_id, question_id) DO UPDATE SET
        status=excluded.status, revision=excluded.revision, reviewed=excluded.reviewed''',
        (draft_id, question_id, status, revision + 1, datetime.now(timezone.utc).isoformat()))
    return revision + 1


def save_question(db, draft_id, question, expected_revision, *, new=False):
    """Atomically validate and save one question; no Flask or importer dependency."""
    db.execute('BEGIN IMMEDIATE')
    draft = get_draft(db, draft_id)
    if type(expected_revision) is not int or expected_revision != draft['revision']:
        raise DraftConflict('This draft changed in another window. Your changes were not saved. Copy any text you want to keep, then reopen the latest question before editing again.')
    bank = draft['bank']
    index = next((i for i, q in enumerate(bank['questions']) if q['id'] == question['id']), None)
    reset_review = False
    if new:
        if index is not None:
            raise ValueError('This question ID already exists.')
        bank['questions'].append(question)
    else:
        if index is None:
            raise KeyError('Question not found.')
        reset_review = bank['questions'][index] != question
        bank['questions'][index] = question
    bank['questionCount'] = len(bank['questions'])
    validate_bank(bank)
    encoded = json.dumps(bank, ensure_ascii=True)
    if len(encoded.encode('utf-8')) > MAX_UPLOAD_BYTES:
        raise ValueError('This draft would exceed the 1 MiB bank limit. Shorten its content before saving.')
    updated = datetime.now(timezone.utc).isoformat()
    db.execute('''INSERT INTO quiz_draft_edits (draft_id, bank, revision, updated) VALUES (?, ?, ?, ?)
        ON CONFLICT(draft_id) DO UPDATE SET bank=excluded.bank, revision=excluded.revision, updated=excluded.updated''',
        (draft_id, encoded, expected_revision + 1, updated))
    if reset_review:
        db.execute('''UPDATE quiz_question_reviews SET status='pending', revision=revision+1, reviewed=?
            WHERE draft_id=? AND question_id=?''', (updated, draft_id, question['id']))
    return expected_revision + 1


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate JSON field: {key[:100]}. Remove the duplicate field.')
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError('JSON cannot contain NaN or Infinity.')


def parse_import(raw, title, category, kind):
    title = text(title.strip(), 'Quiz title', 200)
    if category not in {c['id'] for c in CATEGORIES}:
        raise ValueError('Choose a category from the list.')
    if kind not in ('practice', 'final'):
        raise ValueError('Choose Practice or Final practice quiz.')
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError('The JSON file must be 1 MiB or smaller.')
    try:
        data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
    except UnicodeDecodeError:
        raise ValueError('Save the JSON file using UTF-8 encoding.') from None
    except json.JSONDecodeError as error:
        raise ValueError(f'Invalid JSON at line {error.lineno}, column {error.colno}: {error.msg}.') from None
    except RecursionError:
        raise ValueError('The JSON has too many nested levels. Use the question-bank format.') from None
    pending = [(data, 0)]
    while pending:
        value, depth = pending.pop()
        if depth > 32:
            raise ValueError('The JSON has too many nested levels. Use the question-bank format.')
        if isinstance(value, dict):
            pending.extend((item, depth + 1) for pair in value.items() for item in pair)
        elif isinstance(value, list):
            pending.extend((item, depth + 1) for item in value)
        elif isinstance(value, str):
            try:
                value.encode('utf-8')
            except UnicodeEncodeError:
                raise ValueError('JSON text contains an invalid Unicode character. Re-export the file as UTF-8.') from None
    questions = validate_bank(data)
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,99}', data['quizId']):
        raise ValueError('quizId must start with a letter and contain only letters, numbers, hyphens, or underscores (100 characters maximum).')
    # Retain only supported fields, including provenance, in the existing bank schema.
    bank = {key: data[key] for key in ('quizId', 'domain', 'sourceFile', 'questionCount')}
    bank['questions'] = [
        dict(id=q['id'], domain=q['domain'], sourceSheet=source['sourceSheet'],
             question=q['prompt'], choices=[{'id': key, 'text': value} for key, value in q['choices'].items()],
             correctAnswers=q['correctAnswers'], questionType=q['questionType'], explanation=q['explanation'])
        for source, q in zip(data['questions'], questions.values())
    ]
    return dict(title=title, category=category, kind=kind, bank=bank)


def save_draft(db, draft):
    encoded = json.dumps(draft, sort_keys=True, ensure_ascii=True)
    fingerprint = hashlib.sha256(encoded.encode()).hexdigest()
    draft_id = secrets.token_urlsafe(24)
    db.execute('''INSERT OR IGNORE INTO quiz_drafts
        (id, fingerprint, title, category, kind, bank, created) VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (draft_id, fingerprint, draft['title'], draft['category'], draft['kind'],
         json.dumps(draft['bank'], ensure_ascii=True), datetime.now(timezone.utc).isoformat()))
    saved = db.execute('SELECT id FROM quiz_drafts WHERE fingerprint=?', (fingerprint,)).fetchone()[0]
    return saved
