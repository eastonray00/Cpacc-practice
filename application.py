"""Flask quiz and instructor gradebook for W3Schools Spaces."""
from datetime import timedelta
from functools import wraps
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import Flask, Response, abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.exceptions import HTTPException

from catalog import CATEGORIES, FINAL_ID, load_catalog, version
from drafts import MAX_UPLOAD_BYTES, initialize_drafts, parse_import, save_draft, get_draft
from draft_editor import create_editor, review_context
from records import ROOT, QUIZ, QuestionParser, RecordStore, receipt_page, reporting_record, CSV_FIELDS, csv_record


def allowed_request_origin(origin, host, public_origin):
    """Accept the configured public origin when a host proxy rewrites Host.

    Never infer trust from client-supplied X-Forwarded-Host headers.
    """
    if not origin:
        return True  # Non-browser API clients; JSON-only requests remain required.
    parsed = urlsplit(origin)
    if parsed.scheme not in ('http', 'https') or parsed.username or parsed.password:
        return False
    if parsed.path or parsed.query or parsed.fragment:
        return False
    return origin == public_origin or parsed.netloc == host


def create_app(overrides=None):
    load_dotenv(ROOT / 'w3s-dynamic-storage' / '.env')
    app = Flask(__name__, static_folder=None)
    app.config.update(
        SERVER_VERSION='2026-12-30.1',
        DATABASE=os.environ.get('SQLITE_PATH') or str(ROOT / 'w3s-dynamic-storage' / 'database.db'),
        PUBLIC_ORIGIN=os.environ.get('PUBLIC_ORIGIN', 'https://deservedly-astounded-treasure.w3spaces.com').rstrip('/'),
        MAX_CONTENT_LENGTH=64000,
        SESSION_COOKIE_NAME='cpacc_instructor', SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=True,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=1),
        SESSION_REFRESH_EACH_REQUEST=False,
    )
    if overrides:
        app.config.update(overrides)
    database = Path(app.config['DATABASE'])
    if not database.is_absolute():
        database = ROOT / database
    if database.name == '.env':
        raise ValueError('SQLITE_PATH must point to a database, not the .env file.')
    store = RecordStore(database, QuestionParser(QUIZ.read_text(encoding='utf-8')).questions, 80)
    app.extensions['records'] = store
    quizzes = load_catalog(ROOT, store.questions)
    app.extensions['quizzes'] = quizzes
    with store.connect() as db:
        initialize_drafts(db)
        db.executescript('''
            CREATE TABLE IF NOT EXISTS instructor (username TEXT PRIMARY KEY, password_hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS instructor_sessions (token TEXT PRIMARY KEY, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS login_limits (source TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS app_settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
        ''')
        db.execute('INSERT OR IGNORE INTO app_settings VALUES (?, ?)', ('secret_key', secrets.token_hex(32)))
        app.secret_key = os.environ.get('SECRET_KEY') or db.execute("SELECT value FROM app_settings WHERE name='secret_key'").fetchone()[0]

    def csrf_token():
        if 'csrf' not in session:
            session['csrf'] = secrets.token_urlsafe(32)
        return session['csrf']

    app.jinja_env.globals['csrf_token'] = csrf_token

    @app.before_request
    def import_request_limit():
        # Keep the existing student API limit; only this protected upload accepts more.
        if request.endpoint == 'import_draft':
            request.max_content_length = MAX_UPLOAD_BYTES + 64000
        elif request.endpoint == 'draft_editor.edit_question':
            request.max_content_length = MAX_UPLOAD_BYTES + 64000

    def check_csrf():
        supplied = request.form.get('csrf_token', '')
        if not session.get('csrf') or not secrets.compare_digest(supplied, session['csrf']):
            abort(400, description='This form expired. Reload the page and try again.')

    def authenticated():
        token = session.get('instructor_token')
        if not token:
            return False
        with store.connect() as db:
            row = db.execute('SELECT expires FROM instructor_sessions WHERE token=?', (token,)).fetchone()
        return bool(row and row[0] > time.time())

    def instructor_only(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            if not authenticated():
                return redirect(url_for('login'))
            return function(*args, **kwargs)
        return wrapped

    @app.after_request
    def security_headers(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Content-Security-Policy'] = "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        return response

    @app.errorhandler(sqlite3.Error)
    def database_error(error):
        if request.path.startswith('/api/'):
            return jsonify(error='The result could not be saved. Please retry saving.'), 503
        return render_template('message.html', title='Records temporarily unavailable', message='Please try again. No records were intentionally removed.'), 503

    @app.errorhandler(HTTPException)
    def http_error(error):
        if error.code == 413 and request.endpoint == 'import_draft':
            return render_template('draft_import.html', title='Import a quiz draft', categories=CATEGORIES,
                                   values={}, error='The upload is too large. Choose a JSON file of 1 MiB or smaller.'), 413
        if request.path.startswith('/api/'):
            return jsonify(error=error.description), error.code
        return render_template('message.html', title=error.name, message=error.description), error.code

    def selected_quiz(quiz_id):
        if not isinstance(quiz_id, str) or quiz_id not in quizzes:
            abort(404, description='Quiz not found or not yet published.')
        return quizzes[quiz_id]

    @app.get('/')
    def catalog():
        return render_template('catalog.html', title='Choose a quiz', categories=CATEGORIES, quizzes=list(quizzes.values()))

    @app.get('/CPACC_Quiz_Accessible-3.html')
    def quiz():
        return render_template('quiz.html', quiz=quizzes[FINAL_ID])

    @app.get('/quizzes/<quiz_id>')
    def take_quiz(quiz_id):
        return render_template('quiz.html', quiz=selected_quiz(quiz_id))

    @app.get('/<asset>')
    def asset(asset):
        allowed = {'quiz.js': 'text/javascript', 'timer.js': 'text/javascript', 'CPACC_Quiz.css': 'text/css'}
        if asset not in allowed:
            abort(404)
        return Response((ROOT / asset).read_text(encoding='utf-8'), mimetype=allowed[asset])

    @app.get('/api/config')
    def config():
        chosen = selected_quiz(request.args.get('quizId', FINAL_ID))
        return jsonify(passPercent=80, quizId=chosen['id'], quizTitle=chosen['title'], quizKind=chosen['kind'], quizVersion=version({'schemaVersion': 2, 'quiz': {k: chosen[k] for k in ('id', 'title', 'category', 'kind')}, 'questions': chosen['questions']}), serverVersion=app.config['SERVER_VERSION'])

    def json_body():
        if request.mimetype != 'application/json':
            abort(415, description='JSON required.')
        origin = request.headers.get('Origin')
        if not allowed_request_origin(origin, request.host, app.config['PUBLIC_ORIGIN']):
            abort(403, description='Same-origin requests required.')
        body = request.get_json()
        if not isinstance(body, dict):
            abort(400, description='JSON object required.')
        return body

    @app.post('/api/attempts')
    def start():
        body = json_body()
        try:
            chosen = selected_quiz(body.get('quizId', FINAL_ID))
            return jsonify(store.start(body.get('student'), chosen)), 201
        except ValueError as error:
            abort(400, description=str(error))

    @app.post('/api/attempts/<attempt_id>/submit')
    def submit(attempt_id):
        body = json_body()
        try:
            return jsonify(store.submit(attempt_id, body.get('answers')))
        except ValueError as error:
            abort(400, description=str(error))
        except KeyError as error:
            abort(404, description=error.args[0])

    @app.get('/receipts/<token>')
    def receipt(token):
        as_json = token.endswith('.json')
        try:
            record = store.receipt(token[:-5] if as_json else token)
        except KeyError:
            abort(404, description='Saved result not found.')
        if as_json:
            response = jsonify(record)
            response.headers['Content-Disposition'] = f'attachment; filename="result-{record["attemptId"]}.json"'
            return response
        return receipt_page(record)

    @app.route('/instructor/login', methods=['GET', 'POST'])
    def login():
        error = None
        code = 200
        with store.connect() as db:
            configured = db.execute('SELECT 1 FROM instructor LIMIT 1').fetchone()
        if not configured:
            return render_template('message.html', title='Instructor access is not configured', message='The site administrator must run python manage.py set-instructor on the server before signing in.'), 503
        if request.method == 'POST':
            check_csrf()
            # Use the direct peer address, never trust arbitrary forwarded headers.
            source = hashlib.sha256((request.remote_addr or 'unknown').encode()).hexdigest()
            with store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('DELETE FROM login_limits WHERE expires <= ?', (time.time(),))
                limit = db.execute('SELECT attempts FROM login_limits WHERE source=?', (source,)).fetchone()
                if limit and limit[0] >= 20:
                    error, code = 'Too many sign-in attempts. Please wait five minutes and try again.', 429
                else:
                    db.execute('INSERT INTO login_limits VALUES (?, 1, ?) ON CONFLICT(source) DO UPDATE SET attempts=attempts+1', (source, time.time() + 300))
            if not error:
                with store.connect() as db:
                    row = db.execute('SELECT password_hash FROM instructor WHERE username=?', (request.form.get('username', ''),)).fetchone()
                # Hash verification also runs for unknown usernames.
                valid = check_password_hash(row[0] if row else app.config['DUMMY_PASSWORD_HASH'], request.form.get('password', ''))
                if row and valid:
                    token = secrets.token_urlsafe(32)
                    with store.connect() as db:
                        db.execute('DELETE FROM instructor_sessions WHERE expires <= ?', (time.time(),))
                        db.execute('INSERT INTO instructor_sessions VALUES (?, ?)', (token, time.time() + 3600))
                        db.execute('DELETE FROM login_limits WHERE source=?', (source,))
                    session.clear()
                    session.permanent = True
                    session['instructor_token'] = token
                    return redirect(url_for('gradebook'))
                error, code = 'The username or password is incorrect.', 401
        return render_template('login.html', error=error), code

    app.config['DUMMY_PASSWORD_HASH'] = generate_password_hash(secrets.token_urlsafe(32))

    @app.post('/instructor/logout')
    def logout():
        check_csrf()
        with store.connect() as db:
            db.execute('DELETE FROM instructor_sessions WHERE token=?', (session.get('instructor_token', ''),))
        session.clear()
        return redirect(url_for('login'))

    @app.get('/instructor/drafts')
    @instructor_only
    def drafts():
        with store.connect() as db:
            rows = db.execute('''SELECT d.id, d.title, d.category, d.kind, d.created,
                json_extract(coalesce(e.bank, d.bank), '$.questionCount') FROM quiz_drafts d
                LEFT JOIN quiz_draft_edits e ON e.draft_id=d.id ORDER BY d.created DESC, d.id''').fetchall()
        return render_template('drafts.html', title='Quiz drafts', drafts=rows,
                               categories={c['id']: c['title'] for c in CATEGORIES})

    @app.route('/instructor/drafts/import', methods=['GET', 'POST'])
    @instructor_only
    def import_draft():
        values, error = {}, None
        if request.method == 'POST':
            check_csrf()
            values = {key: request.form.get(key, '') for key in ('title', 'category', 'kind')}
            try:
                upload = request.files.get('bank')
                if upload is None or not upload.filename:
                    raise ValueError('Choose a JSON question-bank file.')
                if not upload.filename.lower().endswith('.json'):
                    raise ValueError('Choose a .json file. Spreadsheet import is not available yet.')
                draft = parse_import(upload.stream.read(MAX_UPLOAD_BYTES + 1), **values)
                with store.connect() as db:
                    draft_id = save_draft(db, draft)
                return redirect(url_for('draft_detail', draft_id=draft_id), code=303)
            except ValueError as problem:
                error = str(problem)
        return render_template('draft_import.html', title='Import a quiz draft', categories=CATEGORIES,
                               values=values, error=error), 400 if error else 200

    @app.get('/instructor/drafts/<draft_id>')
    @instructor_only
    def draft_detail(draft_id):
        with store.connect() as db:
            try:
                draft = get_draft(db, draft_id)
            except KeyError:
                abort(404, description='Draft not found.')
        return render_template('draft_detail.html', title='Review quiz draft', draft=draft,
                               bank=draft['bank'], categories={c['id']: c['title'] for c in CATEGORIES},
                               **review_context(draft, request.args.get('filter'), request.args.get('focus')))

    app.register_blueprint(create_editor(store, instructor_only, check_csrf))

    def filters():
        query = request.args.get('q', '').strip()[:150]
        outcome = request.args.get('outcome', 'all')
        if outcome not in ('all', 'pass', 'fail'):
            abort(400, description='Choose All results, Pass, or Fail.')
        values = dict(q=query, outcome=outcome)
        for key in ('quiz', 'category', 'kind', 'student'):
            values[key] = request.args.get(key, '')
            if len(values[key]) > 150:
                abort(400, description='Filter value is too long.')
        if values['kind'] not in ('', 'practice', 'final'):
            abort(400, description='Choose practice or final.')
        return values

    def matching_records(values):
        # Parameterized filtering uses literal substring search; % and _ are not wildcards.
        where = 'receipt IS NOT NULL'
        params = []
        query, outcome = values['q'], values['outcome']
        if query:
            where += " AND (instr(lower(json_extract(student, '$.name')), lower(?)) > 0 OR instr(lower(json_extract(student, '$.studentId')), lower(?)) > 0)"
            params += [query, query]
        if outcome != 'all':
            where += " AND json_extract(receipt, '$.passed') = ?"
            params.append(1 if outcome == 'pass' else 0)
        for key, field, fallback in [('quiz', 'quizId', 'cpacc-final'), ('category', 'quizCategory', 'final'), ('kind', 'quizKind', 'final')]:
            if values[key]:
                where += f" AND coalesce(json_extract(receipt, '$.{field}'), ?) = ?"
                params += [fallback, values[key]]
        if values['student']:
            where += " AND json_extract(student, '$.studentId') = ?"
            params.append(values['student'])
        return where, params

    @app.get('/instructor')
    @instructor_only
    def gradebook():
        values = filters()
        where, params = matching_records(values)
        try:
            page = max(1, int(request.args.get('page', '1')))
        except ValueError:
            abort(400, description='Invalid page number.')
        with store.connect() as db:
            count = db.execute(f'SELECT count(*) FROM attempts WHERE {where}', params).fetchone()[0]
            pages = max(1, (count + 24) // 25)
            page = min(page, pages)
            rows = db.execute(f"SELECT receipt FROM attempts WHERE {where} ORDER BY json_extract(receipt, '$.completedAt') DESC, id LIMIT 25 OFFSET ?", [*params, (page - 1)*25]).fetchall()
            # Include retired quizzes from saved records, not only today's catalog.
            historical = db.execute("SELECT DISTINCT coalesce(json_extract(receipt, '$.quizId'), 'cpacc-final'), coalesce(json_extract(receipt, '$.quizTitle'), 'CPACC Final Practice Quiz'), coalesce(json_extract(receipt, '$.quizCategory'), 'final') FROM attempts WHERE receipt IS NOT NULL ORDER BY 1, 2").fetchall()
        quiz_options = {row[0]: row[1] for row in historical}
        quiz_options.update({key: quiz['title'] for key, quiz in app.extensions['quizzes'].items()})
        categories = {category['id']: category['title'] for category in CATEGORIES}
        for row in historical:
            categories.setdefault(row[2], row[2])
        if values['quiz']:
            quiz_options.setdefault(values['quiz'], values['quiz'])
        if values['category']:
            categories.setdefault(values['category'], values['category'])
        return render_template('gradebook.html', records=[reporting_record(json.loads(row[0])) for row in rows],
                               title='Student attempt history' if values['student'] else 'Instructor gradebook',
                               filters=values, query=values['q'], outcome=values['outcome'],
                               quiz_options=quiz_options, categories=categories, count=count, page=page, pages=pages)

    @app.get('/instructor/export.csv')
    @instructor_only
    def download_csv():
        values = filters()
        where, params = matching_records(values)
        buffer = io.StringIO(newline='')
        writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS)
        writer.writeheader()
        with store.connect() as db:
            for row in db.execute(f'SELECT receipt FROM attempts WHERE {where} ORDER BY started, id', params):
                writer.writerow(csv_record(json.loads(row[0])))
        return Response('\ufeff' + buffer.getvalue(), mimetype='text/csv', headers={'Content-Disposition': 'attachment; filename="cpacc-grades.csv"'})

    return app


def set_instructor(store, username, password):
    if not username.strip() or len(username) > 150:
        raise ValueError('Enter a username of 1–150 characters.')
    if len(password) < 12:
        raise ValueError('Use a password of at least 12 characters.')
    hashed = generate_password_hash(password)
    with store.connect() as db:
        db.execute('DELETE FROM instructor')
        db.execute('INSERT INTO instructor VALUES (?, ?)', (username.strip(), hashed))
        db.execute('DELETE FROM instructor_sessions')
        db.execute('DELETE FROM login_limits')
