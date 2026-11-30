// The server grades answers and owns the saved completion record.
const quizState = { questions: [], currentIndex: 0, phase: 'loading', attempt: null, answers: null };
const el = id => document.getElementById(id);
const status = message => { el('saveStatus').textContent = message; };

async function request(path, body) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(path, {
      signal: controller.signal,
      ...(body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {})
    });
    const isJson = (response.headers.get('content-type') || '').includes('application/json');
    if (!isJson) {
      throw new Error(`The hosting service returned HTTP ${response.status} instead of a quiz response for ${path}. Please report this message to the instructor.`);
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `The server returned HTTP ${response.status}.`);
    return data;
  } finally { clearTimeout(timeout); }
}

function updateControls() {
  const active = quizState.phase === 'active';
  el('prevBtn').disabled = !active || quizState.currentIndex === 0;
  el('nextBtn').disabled = !active;
  el('submitBtn').disabled = !active;
  el('startBtn').disabled = quizState.phase !== 'ready';
  el('retryBtn').disabled = !['active', 'complete'].includes(quizState.phase);
  el('saveRetryBtn').hidden = quizState.phase !== 'save-failed';
  el('studentDetails').disabled = !['ready', 'complete'].includes(quizState.phase);
  el('shuffleMode').disabled = !['ready', 'complete'].includes(quizState.phase);
}

function renderQuestion() {
  quizState.questions.forEach((fs, idx) => { fs.style.display = idx === quizState.currentIndex ? 'block' : 'none'; });
  el('prevBtn').textContent = 'Previous (Alt+Shift+P)';
  el('nextBtn').textContent = quizState.currentIndex === quizState.questions.length - 1 ? 'Submit (Alt+Shift+N)' : 'Next (Alt+Shift+N)';
  updateControls();
  const legend = quizState.questions[quizState.currentIndex].querySelector('legend');
  legend.tabIndex = -1;
  legend.focus();
}

function setDomainBreakdownState(expanded) {
  el('domainToggleBtn').setAttribute('aria-expanded', String(expanded));
  el('domainToggleBtn').textContent = expanded ? 'Hide domain breakdown' : 'Show domain breakdown';
  el('domainBreakdown').hidden = !expanded;
}
window.openDomainBreakdown = () => setDomainBreakdownState(true);
window.closeDomainBreakdown = () => setDomainBreakdownState(false);

function renderDomainBreakdown(rows) {
  const table = document.createElement('table');
  table.innerHTML = '<caption>Score by domain</caption><thead><tr><th scope="col">Domain</th><th scope="col">Correct</th><th scope="col">Total</th><th scope="col">Percent</th></tr></thead><tbody></tbody>';
  rows.forEach(row => {
    const tr = document.createElement('tr');
    [row.domain, row.correct, row.total, `${row.pct}%`].forEach((value, index) => {
      const cell = document.createElement(index === 0 ? 'th' : 'td');
      if (index === 0) cell.scope = 'row';
      cell.textContent = value;
      tr.appendChild(cell);
    });
    table.querySelector('tbody').appendChild(tr);
  });
  el('domainBreakdown').replaceChildren(table);
}

function showReceipt(receipt) {
  quizState.phase = 'complete';
  try { sessionStorage.removeItem('cpacc.pending.v1'); } catch { /* optional cache */ }
  el('resultText').textContent = `${receipt.passed ? 'PASS' : 'FAIL'} — You got ${receipt.correct} out of ${receipt.total} correct (${receipt.percent}%). Passing threshold: ${receipt.passPercent}%.`;
  el('recordDetails').textContent = `Student: ${receipt.student.name} • ID: ${receipt.student.studentId} • Completed: ${new Date(receipt.completedAt).toLocaleString()} • Record: ${receipt.attemptId}`;
  el('receiptLink').href = receipt.verificationPath;
  el('downloadLink').href = `${receipt.verificationPath}.json`;
  el('savedRecord').hidden = false;
  renderDomainBreakdown(receipt.domains);
  el('domainToggleBtn').disabled = false;
  setDomainBreakdownState(false);
  status('Result saved to the quiz server. Keep the receipt link or download a copy for your records.');
  updateControls();
  el('resultText').focus();
}

async function saveResult() {
  if (!['active', 'save-failed'].includes(quizState.phase)) return;
  quizState.phase = 'saving';
  updateControls();
  status('Saving and grading your answers…');
  try {
    showReceipt(await request(`/api/attempts/${quizState.attempt.attemptId}/submit`, { answers: quizState.answers }));
  } catch (error) {
    quizState.phase = 'save-failed';
    const detail = error.name === 'AbortError' ? 'The request timed out.' : error.message || 'Check the server connection.';
    status(`Saving could not be confirmed. ${detail} Your answers are locked. Choose Retry saving when the issue is resolved; it will not create a duplicate result.`);
    updateControls();
    el('saveRetryBtn').focus();
  }
}

function submitQuiz() {
  if (quizState.phase !== 'active') return;
  const unanswered = quizState.questions.filter(fs => !fs.querySelector('input:checked')).length;
  if (!window.confirm(`Submit your answers now? ${unanswered} unanswered question(s) will count as incorrect. You will not be able to change your answers.`)) return;
  stopTimer();
  quizState.answers = Object.fromEntries(quizState.questions.map(fs => [fs.id, fs.querySelector('input:checked')?.id || null]));
  try {
    sessionStorage.setItem('cpacc.pending.v1', JSON.stringify({ attempt: quizState.attempt, answers: quizState.answers }));
  } catch { /* Server saving still works when browser storage is unavailable. */ }
  quizState.questions.forEach(fs => {
    fs.style.display = 'none';
    fs.querySelectorAll('input').forEach(input => { input.disabled = true; });
  });
  saveResult();
}

async function startQuiz() {
  if (!['ready', 'active', 'complete'].includes(quizState.phase)) return;
  if (quizState.phase === 'active' && !window.confirm('Start a new attempt? Your current answers will be discarded.')) return;
  if (!el('setupForm').reportValidity()) return;
  const student = { name: el('studentName').value.trim(), studentId: el('studentId').value.trim() };
  if (!student.name || !student.studentId) { status('Enter your name and student ID.'); return; }
  const previousPhase = quizState.phase;
  quizState.phase = 'starting';
  updateControls();
  status('Creating your attempt…');
  try {
    quizState.attempt = await request('/api/attempts', { student });
    quizState.phase = 'active';
    quizState.answers = null;
    quizState.currentIndex = 0;
    quizState.questions = Array.from(document.querySelectorAll('#quizContainer fieldset'));
    if (el('shuffleMode').checked) {
      for (let i = quizState.questions.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [quizState.questions[i], quizState.questions[j]] = [quizState.questions[j], quizState.questions[i]];
      }
    }
    quizState.questions.forEach(fs => fs.querySelectorAll('input').forEach(input => { input.disabled = false; input.checked = false; }));
    el('resultText').textContent = '';
    el('savedRecord').hidden = true;
    el('domainBreakdown').replaceChildren();
    el('domainToggleBtn').disabled = true;
    setDomainBreakdownState(false);
    startTimer();
    renderQuestion();
    status(`Attempt started. Passing threshold: ${quizState.attempt.passPercent}%.`);
  } catch (error) {
    quizState.phase = previousPhase;
    status(`Could not start a recorded attempt. ${error.name === 'AbortError' ? 'The request timed out. Please try again.' : error.message || 'Check the server connection and try again.'}`);
    updateControls();
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  quizState.questions = Array.from(document.querySelectorAll('#quizContainer fieldset'));
  quizState.questions.forEach(fs => { fs.style.display = 'none'; });
  updateControls();
  el('setupForm').addEventListener('submit', e => { e.preventDefault(); startQuiz(); });
  el('startBtn').addEventListener('click', startQuiz);
  el('retryBtn').addEventListener('click', startQuiz);
  el('saveRetryBtn').addEventListener('click', saveResult);
  el('submitBtn').addEventListener('click', submitQuiz);
  el('quizForm').addEventListener('submit', e => { e.preventDefault(); submitQuiz(); });
  el('prevBtn').addEventListener('click', () => {
    if (quizState.phase === 'active' && quizState.currentIndex > 0) { quizState.currentIndex--; renderQuestion(); }
  });
  el('nextBtn').addEventListener('click', () => {
    if (quizState.phase !== 'active') return;
    if (quizState.currentIndex === quizState.questions.length - 1) submitQuiz();
    else { quizState.currentIndex++; renderQuestion(); }
  });
  el('domainToggleBtn').addEventListener('click', () => setDomainBreakdownState(el('domainToggleBtn').getAttribute('aria-expanded') !== 'true'));
  document.addEventListener('keydown', e => {
    if (e.altKey && e.shiftKey && ['KeyN', 'KeyP'].includes(e.code)) {
      e.preventDefault();
      el(e.code === 'KeyN' ? 'nextBtn' : 'prevBtn').click();
    }
  });
  try {
    const config = await request('/api/config');
    el('passingPolicy').textContent = `Passing threshold: ${config.passPercent}%. Unanswered questions count as incorrect. The 120-minute timer is a practice aid; it does not automatically submit the quiz.`;
    quizState.phase = 'ready';
    status('Ready. Enter your student details, then start the quiz.');
    try {
      const pending = JSON.parse(sessionStorage.getItem('cpacc.pending.v1'));
      if (pending?.attempt?.attemptId && pending.answers) {
        quizState.attempt = pending.attempt;
        quizState.answers = pending.answers;
        quizState.phase = 'save-failed';
        status('A pending submission was recovered. Choose Retry saving to retrieve or save its result.');
      }
    } catch { /* Storage is optional. */ }
  } catch {
    status('Recording server unavailable. Run python server.py in the project folder, then open http://127.0.0.1:8000. If the server is already running, restore the connection and reload this page.');
  }
  updateControls();
});
