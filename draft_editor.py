"""Instructor editing interface. Import routes do not depend on this module."""
from collections import Counter
import secrets

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from drafts import DraftConflict, get_draft, save_question, save_review


REVIEW_LABELS = {'pending': 'Pending review', 'flagged': 'Flagged', 'approved': 'Approved'}
REVIEW_FILTERS = {'all': 'All questions', 'unapproved': 'All unapproved (pending and flagged)', **REVIEW_LABELS}
# The spreadsheet converter used to embed a temporary status in the explanation.
IMPORT_NOTICE = 'DRAFT: Proposed answer derived from the source explanation; instructor approval is pending.'


def review_filter(value):
    return value if value in REVIEW_FILTERS else 'all'


def review_context(draft, selected, focus):
    """Keep the original numbering and position even if a decision removes a match."""
    selected = review_filter(selected)
    counts = Counter()
    rows = []
    current = None
    for number, question in enumerate(draft['bank']['questions'], 1):
        review = draft['reviews'].get(question['id'], {})
        status = review.get('status', 'pending')
        counts[status] += 1
        explanation = question['explanation']
        if status != 'pending' and explanation.startswith(IMPORT_NOTICE):
            # Keep the original text in storage and retain any specific review warnings.
            explanation = 'Answer derived from the source explanation.' + explanation[len(IMPORT_NOTICE):]
        row = dict(number=number, question=question, status=status, explanation=explanation,
                   review_revision=review.get('revision', 0))
        if question['id'] == focus:
            current = row
        if selected in ('all', status) or (selected == 'unapproved' and status != 'approved'):
            rows.append(row)
    position = None
    if current and rows:
        position = next((row for row in rows if row['number'] >= current['number']), rows[0])
    return dict(rows=rows, counts=counts, current=current, position=position,
                selected=selected, filters=REVIEW_FILTERS, labels=REVIEW_LABELS)


def draft_url(draft_id, question_id, selected):
    return url_for('draft_detail', draft_id=draft_id, filter=review_filter(selected),
                   focus=question_id, _anchor='review-position' if question_id else None)


def question_from_form(form, original):
    """Keep identifiers/provenance stable; let the shared bank validator check content."""
    def normalize(value):
        return value.replace('\r\n', '\n').replace('\r', '\n').strip()

    # Browsers post CRLF line endings and return controls in form order.
    # Preserve the imported representation when neither change is an edit.
    def edited_text(name, previous):
        value = normalize(form.get(name, ''))
        return previous if value == normalize(previous) else value

    previous = {c['id']: c['text'] for c in original['choices']}
    choices = {key: edited_text('choice_' + key, previous.get(key, ''))
               for key in 'ABCDE' if form.get('choice_' + key, '').strip()}
    answers = form.getlist('correctAnswers')
    if sorted(answers) == sorted(original['correctAnswers']):
        answers = original['correctAnswers']
    return dict(original,
                question=edited_text('question', original['question']),
                domain=edited_text('domain', original['domain']),
                questionType=form.get('questionType', ''),
                explanation=edited_text('explanation', original['explanation']),
                choices=original['choices'] if choices == previous else
                        [{'id': key, 'text': value} for key, value in choices.items()],
                correctAnswers=answers)


def create_editor(store, instructor_only, check_csrf):
    editor = Blueprint('draft_editor', __name__)

    @editor.post('/instructor/drafts/<draft_id>/questions/<question_id>/review')
    @instructor_only
    def review_question(draft_id, question_id):
        check_csrf()
        back = draft_url(draft_id, question_id, request.form.get('filter'))
        try:
            revision = int(request.form.get('revision', ''))
            review_revision = int(request.form.get('review_revision', ''))
        except ValueError:
            abort(400, description='The review form is incomplete. Reopen the draft and try again.')
        try:
            with store.connect() as db:
                save_review(db, draft_id, question_id, request.form.get('status'), revision, review_revision)
        except DraftConflict as problem:
            return render_template('message.html', title='Review not saved', message=str(problem),
                                   return_url=back), 409
        except KeyError:
            abort(404, description='Draft or question not found.')
        except ValueError as problem:
            abort(400, description=str(problem))
        flash('Review saved.', category=f'{draft_id}/{question_id}')
        return redirect(back, code=303)

    @editor.route('/instructor/drafts/<draft_id>/questions/new', methods=['GET', 'POST'])
    @editor.route('/instructor/drafts/<draft_id>/questions/<question_id>/edit', methods=['GET', 'POST'])
    @instructor_only
    def edit_question(draft_id, question_id=None):
        with store.connect() as db:
            try:
                draft = get_draft(db, draft_id)
            except KeyError:
                abort(404, description='Draft not found.')
        new = question_id is None
        original = next((q for q in draft['bank']['questions'] if q['id'] == question_id), None)
        if not new and original is None:
            abort(404, description='Question not found.')
        if new:
            original = dict(id='q' + secrets.token_hex(8), domain=draft['bank']['domain'],
                            sourceSheet='Instructor editor', question='', choices=[],
                            correctAnswers=[], questionType='single', explanation='')
        values = original
        selected = review_filter(request.args.get('filter'))
        revision, error, status = draft['revision'], None, 200
        if request.method == 'POST':
            check_csrf()
            values = question_from_form(request.form, original)
            try:
                revision = int(request.form.get('revision', ''))
                with store.connect() as db:
                    save_question(db, draft_id, values, revision, new=new)
                flash('Question saved to this private draft.', category=f"{draft_id}/{values['id']}")
                return redirect(draft_url(draft_id, values['id'], selected), code=303)
            except DraftConflict as problem:
                error, status = str(problem), 409
            except ValueError as problem:
                error, status = str(problem), 400
                if 'revision' not in request.form or not request.form['revision'].isdigit():
                    error = 'The edit form is out of date. Reopen the question and try again.'
        return render_template('draft_question_edit.html', title='Add a question' if new else 'Edit draft question',
                               back=draft_url(draft_id, question_id, selected),
                               review_status=REVIEW_LABELS[draft['reviews'].get(question_id, {}).get('status', 'pending')],
                               draft=draft, question=values, choices={c['id']: c['text'] for c in values['choices']},
                               revision=revision, new=new, error=error, status=status), status

    return editor
