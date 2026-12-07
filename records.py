"""CPACC practice quiz records. Python 3.10+, standard library only."""
from contextlib import contextmanager
import csv
import hashlib
import html
from html.parser import HTMLParser
from catalog import FINAL_ID, public_questions, version
import json
from pathlib import Path
import re
import secrets
import sqlite3
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
QUIZ = ROOT / "CPACC_Quiz_Accessible-3.html"
NOTICE = "Practice quiz result only. Student identity is self-reported; this is not an official CPACC certification."


def now():
    return datetime.now(timezone.utc).isoformat()


def normalize(value):
    return " ".join(value.split())


class QuestionParser(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.questions = {}
        self.current = None
        self.capture = None
        self.feed(source)
        if not self.questions:
            raise ValueError("No quiz questions found.")
        for question in self.questions.values():
            answer = normalize(question.pop("answer").removeprefix("Correct answer:"))
            matches = [key for key, value in question["choices"].items() if normalize(value) == answer]
            if len(matches) != 1:
                raise ValueError(f"Ambiguous answer key: {question['id']}")
            question["correctChoice"] = matches[0]

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "fieldset" and attrs.get("data-domain"):
            self.current = {"id": attrs["id"], "domain": attrs["data-domain"], "prompt": "", "choices": {}, "answer": ""}
            self.questions[attrs["id"]] = self.current
        if not self.current:
            return
        if tag == "legend":
            self.capture = "prompt"
        if tag == "label":
            self.capture = attrs.get("for")
            self.current["choices"][self.capture] = ""
        if tag == "div" and attrs.get("class") == "correct-answer":
            self.capture = "answer"

    def handle_data(self, data):
        if self.current and self.capture:
            if self.capture in ("answer", "prompt"):
                self.current[self.capture] += data
            else:
                self.current["choices"][self.capture] += data

    def handle_endtag(self, tag):
        if tag in ("label", "div", "legend"):
            self.capture = None
        if tag == "fieldset":
            self.current = None


class RecordStore:
    def __init__(self, path, questions, threshold=80):
        self.path = path
        self.questions = questions
        self.threshold = threshold
        self.version = hashlib.sha256(json.dumps(questions, sort_keys=True).encode()).hexdigest()[:16]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, student TEXT NOT NULL, started TEXT NOT NULL, bank TEXT NOT NULL, threshold INTEGER NOT NULL, receipt TEXT)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with db:
                yield db
        finally:
            db.close()

    def start(self, student, quiz=None):
        if not isinstance(student, dict):
            raise ValueError("Student details are required.")
        if any(not isinstance(student.get(key), str) for key in ("name", "studentId")):
            raise ValueError("Student name and ID must be text.")
        student = {key: student[key].strip() for key in ("name", "studentId")}
        if any(not value or len(value) > 150 for value in student.values()):
            raise ValueError("Enter a name and student ID, each at most 150 characters.")
        bank = self.questions if quiz is None else quiz['questions']
        if not bank:
            raise ValueError("This quiz has no published questions.")
        snapshot = bank if quiz is None else {'schemaVersion': 2, 'quiz': {
            key: quiz[key] for key in ('id', 'title', 'category', 'kind')}, 'questions': bank}
        attempt_id = secrets.token_urlsafe(24)
        started = now()
        with self.connect() as db:
            db.execute("INSERT INTO attempts VALUES (?, ?, ?, ?, ?, NULL)",
                       (attempt_id, json.dumps(student), started, json.dumps(snapshot), self.threshold))
        result = {"attemptId": attempt_id, "startedAt": started, "passPercent": self.threshold}
        if quiz is not None:
            result.update(quizId=quiz['id'], quizTitle=quiz['title'], quizKind=quiz['kind'],
                          quizVersion=version(snapshot), questions=public_questions(bank))
        return result

    def submit(self, attempt_id, answers):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT student, started, bank, threshold, receipt FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
            if not row:
                raise KeyError("Attempt not found. Start a new quiz.")
            if row[4]:
                return json.loads(row[4])
            snapshot = json.loads(row[2])
            modern = snapshot.get('schemaVersion') == 2
            bank = snapshot['questions'] if modern else snapshot
            metadata = snapshot['quiz'] if modern else {
                'id': FINAL_ID, 'title': 'CPACC Accessible Practice Quiz', 'kind': 'final', 'category': 'final'}
            if not isinstance(answers, dict) or set(answers) - set(bank):
                raise ValueError("Invalid question IDs.")
            selected = {}
            for key, question in bank.items():
                value = answers.get(key)
                if 'correctAnswers' in question:
                    if value is None:
                        value = []
                    if (not isinstance(value, list) or
                            any(not isinstance(v, str) or v not in question['choices'] for v in value) or
                            len(value) != len(set(value)) or
                            (question['questionType'] == 'single' and len(value) > 1)):
                        raise ValueError("Invalid answer choices.")
                    selected[key] = sorted(value)
                else:
                    if value is not None and (not isinstance(value, str) or value not in question['choices']):
                        raise ValueError("Invalid answer choice.")
                    selected[key] = value
            domains = {}
            review = []
            score = 0
            for key, question in bank.items():
                correct = (set(selected[key]) == set(question['correctAnswers']) if 'correctAnswers' in question
                           else selected[key] == question['correctChoice'])
                score += correct
                domain = domains.setdefault(question['domain'], {'domain': question['domain'], 'correct': 0, 'total': 0})
                domain['total'] += 1
                domain['correct'] += correct
                if metadata['kind'] == 'practice':
                    review.append({'id': key, 'question': question['prompt'], 'choices': question['choices'],
                                   'selectedAnswers': selected[key], 'correctAnswers': question['correctAnswers'],
                                   'correct': correct, 'explanation': question.get('explanation', '')})
            for domain in domains.values():
                domain['pct'] = int(domain['correct'] / domain['total'] * 100 + .5)
            finished = now()
            receipt = {
                'schemaVersion': 2 if modern else 1, 'attemptId': attempt_id,
                'quizId': metadata['id'], 'quizTitle': metadata['title'],
                'quizKind': metadata['kind'], 'quizCategory': metadata['category'],
                'quizVersion': version(snapshot), 'student': json.loads(row[0]),
                'startedAt': row[1], 'completedAt': finished,
                'durationSeconds': max(0, int((datetime.fromisoformat(finished) - datetime.fromisoformat(row[1])).total_seconds())),
                'correct': score, 'total': len(bank), 'percent': round(score / len(bank) * 100, 2),
                'passPercent': row[3], 'passed': score * 100 >= row[3] * len(bank),
                'unanswered': sum(not value for value in selected.values()),
                'domains': sorted(domains.values(), key=lambda item: item['domain']),
                'answers': selected, 'notice': NOTICE, 'verificationPath': f'/receipts/{attempt_id}',
            }
            if review:
                receipt['review'] = review
            db.execute('UPDATE attempts SET receipt = ? WHERE id = ?', (json.dumps(receipt), attempt_id))
            return receipt

    def receipt(self, attempt_id):
        with self.connect() as db:
            row = db.execute("SELECT receipt FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
        if not row or not row[0]:
            raise KeyError("Saved result not found.")
        return json.loads(row[0])


def receipt_page(record):
    escape = lambda value: html.escape(str(value))
    pairs = [("Quiz", record.get("quizTitle", "CPACC Accessible Practice Quiz")), ("Quiz type", record.get("quizKind", "final")), ("Student", record["student"]["name"]), ("Student ID", record["student"]["studentId"]),
             ("Result", "PASS" if record["passed"] else "FAIL"),
             ("Score", f"{record['correct']} / {record['total']} ({record['percent']}%)"),
             ("Passing threshold", f"{record['passPercent']}%"), ("Started (UTC)", record["startedAt"]),
             ("Completed (UTC)", record["completedAt"]), ("Duration (seconds)", record["durationSeconds"]),
             ("Unanswered", record["unanswered"]), ("Record ID", record["attemptId"]), ("Quiz version", record["quizVersion"])]
    details = "".join(f"<dt>{escape(key)}</dt><dd>{escape(value)}</dd>" for key, value in pairs)
    rows = "".join(f"<tr><th scope='row'>{escape(d['domain'])}</th><td>{d['correct']} / {d['total']}</td><td>{d['pct']}%</td></tr>" for d in record["domains"])
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Saved practice quiz result</title><link rel="stylesheet" href="/CPACC_Quiz.css"></head>
<body><main><h1>Saved practice quiz result</h1><p>This record was retrieved from the quiz server.</p><dl>{details}</dl>
<table><caption>Score by domain</caption><thead><tr><th scope="col">Domain</th><th scope="col">Score</th><th scope="col">Percent</th></tr></thead><tbody>{rows}</tbody></table>
<p>{escape(NOTICE)}</p><p>Verification path: {escape(record['verificationPath'])}</p>
<p class="no-print">Use your browser’s Print command to print or save as PDF. <a href="{escape(record['verificationPath'])}.json" download>Download JSON record</a></p></main></body></html>"""


CSV_FIELDS = ['attemptId', 'name', 'studentId', 'passed', 'correct', 'total', 'percent',
              'passPercent', 'startedAt', 'completedAt', 'durationSeconds', 'quizVersion',
              'quizId', 'quizTitle', 'quizCategory', 'quizKind']


def reporting_record(record):
    """Supply legacy metadata for reporting without modifying saved receipts."""
    return {'quizId': 'cpacc-final', 'quizTitle': 'CPACC Final Practice Quiz',
            'quizCategory': 'final', 'quizKind': 'final', **record}


def csv_record(record):
    record = reporting_record(record)
    record = {**record, **record['student']}
    def safe(value):
        text = str(value)
        return "'" + text if text.lstrip().startswith(('=', '+', '-', '@')) or text.startswith(('\t', '\r', '\n')) else text
    return {key: safe(record[key]) for key in CSV_FIELDS}


def export_csv(store, target):
    with store.connect() as db, open(target, "w", newline="", encoding="utf-8-sig") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in db.execute("SELECT receipt FROM attempts WHERE receipt IS NOT NULL ORDER BY started"):
            writer.writerow(csv_record(json.loads(row[0])))



def import_records(store, source):
    source = Path(source).resolve(strict=True)
    if source == Path(store.path).resolve():
        raise ValueError('Source and destination databases must be different.')
    # Read-only import preserves original IDs, snapshots, timestamps, and receipts.
    old = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
    try:
        rows = old.execute('SELECT id, student, started, bank, threshold, receipt FROM attempts').fetchall()
    finally:
        old.close()
    imported = 0
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for row in rows:
            existing = db.execute('SELECT id, student, started, bank, threshold, receipt FROM attempts WHERE id=?', (row[0],)).fetchone()
            if existing:
                if existing != row:
                    raise ValueError('Conflicting attempt ID. Import rolled back; no existing records changed.')
                continue
            db.execute('INSERT INTO attempts VALUES (?, ?, ?, ?, ?, ?)', row)
            imported += 1
    return imported
