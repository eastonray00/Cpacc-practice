"""Instructor editing interface. Import routes do not depend on this module."""
import secrets

from flask import Blueprint, abort, redirect, render_template, request, url_for

from drafts import DraftConflict, get_draft, save_question


def question_from_form(form, original):
    """Keep identifiers/provenance stable; let the shared bank validator check content."""
    question = dict(original)
    question.update(question=form.get('question', '').strip(),
                    domain=form.get('domain', '').strip(),
                    questionType=form.get('questionType', ''),
                    explanation=form.get('explanation', '').strip(),
                    choices=[{'id': key, 'text': form.get('choice_' + key, '').strip()}
                             for key in 'ABCDE' if form.get('choice_' + key, '').strip()],
                    correctAnswers=form.getlist('correctAnswers'))
    return question


def create_editor(store, instructor_only, check_csrf):
    editor = Blueprint('draft_editor', __name__)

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
        revision, error, status = draft['revision'], None, 200
        if request.method == 'POST':
            check_csrf()
            values = question_from_form(request.form, original)
            try:
                revision = int(request.form.get('revision', ''))
                with store.connect() as db:
                    save_question(db, draft_id, values, revision, new=new)
                return redirect(url_for('draft_detail', draft_id=draft_id, saved=values['id'], _anchor=values['id']), code=303)
            except DraftConflict as problem:
                error, status = str(problem), 409
            except ValueError as problem:
                error, status = str(problem), 400
                if 'revision' not in request.form or not request.form['revision'].isdigit():
                    error = 'The edit form is out of date. Reopen the question and try again.'
        return render_template('draft_question_edit.html', title='Add a question' if new else 'Edit draft question',
                               draft=draft, question=values, choices={c['id']: c['text'] for c in values['choices']},
                               revision=revision, new=new, error=error, status=status), status

    return editor
