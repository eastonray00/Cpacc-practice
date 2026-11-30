// quiz.js — all quiz navigation, shuffle, retry, submit

// Single state object for the quiz
const quizState = {
  questions: [],
  currentIndex: 0,
  shuffleMode: false,
  started: false
};

const QUIZ_DATA_FILES = [
  'domain1Quiz1.json',
  'domain2Quiz1.json'
];

// Helper Functions

function shuffleArray(arr) {
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
}
function confirmSubmit() {
  return window.confirm('Submit your answers now? You will not be able to change them.');
}

function renderQuestion() {
  if (!quizState.started || !quizState.questions.length) return;

  quizState.questions.forEach((fs, idx) => {
    fs.style.display = idx === quizState.currentIndex ? 'block' : 'none';
  });
  // Update nav buttons with shortcut hints
  const prevBtn = document.getElementById('prevBtn');
  const nextBtn = document.getElementById('nextBtn');
  prevBtn.disabled = quizState.currentIndex === 0;
  prevBtn.textContent = 'Previous (Alt+Shift+P)';
  nextBtn.textContent =
    quizState.currentIndex === quizState.questions.length - 1
      ? 'Submit (Alt+Shift+N)'
      : 'Next (Alt+Shift+N)';


  // Accessibility: focus question legend
  const legend = quizState.questions[quizState.currentIndex].querySelector('legend');
  legend.setAttribute('tabindex', '-1');
  legend.focus();
}

function resetInputs() {
  quizState.questions.forEach(fs => {
    fs.querySelectorAll('input').forEach(input => {
      input.disabled = false;
      input.checked = false;
    });
    const correctDiv = fs.querySelector('.correct-answer');
    if (correctDiv) correctDiv.style.display = 'none';
    fs.style.display = 'none';
  });
}

function formatCorrectAnswerText(question) {
  const correctChoices = question.choices.filter(choice =>
    question.correctAnswers.includes(choice.id)
  );

  const answerLabel = correctChoices
    .map(choice => `${choice.id}. ${choice.text}`)
    .join('; ');

  return question.explanation
    ? `Correct answer: ${answerLabel}. ${question.explanation}`
    : `Correct answer: ${answerLabel}`;
}

function buildQuestionFieldset(question, index) {
  const fieldset = document.createElement('fieldset');
  fieldset.id = `q${index}`;
  fieldset.dataset.domain = question.domain;
  fieldset.dataset.questionType = question.questionType;
  fieldset.dataset.correctAnswers = JSON.stringify(question.correctAnswers);

  const legend = document.createElement('legend');
  legend.textContent = question.question;
  fieldset.appendChild(legend);

  question.choices.forEach((choice, choiceIndex) => {
    const label = document.createElement('label');
    label.htmlFor = `q${index}_opt${choiceIndex}`;

    const input = document.createElement('input');
    input.id = label.htmlFor;
    input.name = `q${index}`;
    input.type = question.questionType === 'multi' ? 'checkbox' : 'radio';
    input.value = choice.id;

    label.appendChild(input);
    label.append(` ${choice.text}`);
    fieldset.appendChild(label);
    fieldset.appendChild(document.createElement('br'));
  });

  const correctDiv = document.createElement('div');
  correctDiv.className = 'correct-answer';
  correctDiv.id = `correct${index}`;
  correctDiv.textContent = formatCorrectAnswerText(question);
  correctDiv.style.display = 'none';
  fieldset.appendChild(correctDiv);

  return fieldset;
}

function renderQuizQuestions(questions) {
  const container = document.getElementById('quizContainer');
  if (!container) return;

  container.innerHTML = '';
  const fieldsets = questions.map(buildQuestionFieldset);
  fieldsets.forEach(fieldset => {
    fieldset.style.display = 'none';
    container.appendChild(fieldset);
  });

  quizState.questions = fieldsets;
}

async function loadQuizQuestions() {
  const quizDataSets = await Promise.all(
    QUIZ_DATA_FILES.map(async filePath => {
      const response = await fetch(filePath);
      if (!response.ok) {
        throw new Error(`Failed to load quiz data from ${filePath}: ${response.status}`);
      }

      return response.json();
    })
  );

  const combinedQuestions = quizDataSets.flatMap(data => data.questions || []);
  renderQuizQuestions(combinedQuestions);
}
// --- helpers for per-domain breakdown ---------------------------------------
function isQuestionCorrect(fieldset) {
  const selectedValues = Array.from(fieldset.querySelectorAll('input:checked'))
    .map(input => input.value)
    .sort();
  const correctValues = JSON.parse(fieldset.dataset.correctAnswers || '[]').sort();

  if (selectedValues.length !== correctValues.length) return false;
  return selectedValues.every((value, index) => value === correctValues[index]);
}

function computeDomainStats() {
  const totals = {};
  const corrects = {};

  quizState.questions.forEach((fs) => {
    const domain = fs.dataset.domain || 'Unlabeled';
    totals[domain] = (totals[domain] || 0) + 1;
    if (isQuestionCorrect(fs)) {
      corrects[domain] = (corrects[domain] || 0) + 1;
    }
  });

  return Object.keys(totals).sort().map(d => {
    const c = corrects[d] || 0;
    const t = totals[d];
    return { domain: d, correct: c, total: t, pct: Math.round((c / t) * 100) };
  });
}

function renderDomainBreakdown(rows) {
  const host = document.getElementById('domainBreakdown');
  if (!host) return;
  host.innerHTML = '';

  const table = document.createElement('table');
  table.innerHTML = `
    <caption>Score by domain</caption>
    <thead>
      <tr><th scope="col">Domain</th><th scope="col">Correct</th><th scope="col">Total</th><th scope="col">Percent</th></tr>
    </thead>
    <tbody></tbody>`;
  const tbody = table.querySelector('tbody');

  rows.forEach(({domain, correct, total, pct}) => {
    const tr = document.createElement('tr');
    tr.innerHTML = `<th scope="row">${domain}</th><td>${correct}</td><td>${total}</td><td>${pct}%</td>`;
    tbody.appendChild(tr);
  });

  host.appendChild(table);
  host.setAttribute('aria-live', 'polite');
}
// Domain Breakdown Accordion Helpers (non-invasive)
function setDomainBreakdownState(expanded) {
  const btn = document.getElementById('domainToggleBtn');
  const panel = document.getElementById('domainBreakdown');
  if (!btn || !panel) return;
  btn.setAttribute('aria-expanded', String(expanded));
  panel.hidden = !expanded;
  panel.setAttribute('aria-hidden', String(!expanded));
  const showLabel = btn.getAttribute('data-label-show') || 'Show domain breakdown';
  const hideLabel = btn.getAttribute('data-label-hide') || 'Hide domain breakdown';
  btn.textContent = expanded ? hideLabel : showLabel;
}

// Optional globals if other code wants to drive the panel explicitly
window.openDomainBreakdown = function openDomainBreakdown() { setDomainBreakdownState(true); };
window.closeDomainBreakdown = function closeDomainBreakdown() { setDomainBreakdownState(false); };


function submitQuiz() {
  // Mute the question container so its updates don't collide with the result announcement
  const qc = document.getElementById('quizContainer');
  if (qc) {
    qc.setAttribute('aria-live', 'off');
    qc.setAttribute('aria-busy', 'true');
  }




  // Hide everything first so we don't flash the current question's answer
  quizState.questions.forEach(fs => fs.style.display = 'none');
  let score = 0;

  quizState.questions.forEach((fieldset, index) => {
    if (isQuestionCorrect(fieldset)) score++;

    const correctDiv = fieldset.querySelector('.correct-answer');
    if (correctDiv) correctDiv.style.display = 'block';

    fieldset.querySelectorAll('input').forEach(input => input.disabled = true);
  });

  const percent = Math.round((score / quizState.questions.length) * 100);
  const resultArea = document.getElementById('resultText');
  resultArea.textContent = `You got ${score} out of ${quizState.questions.length} correct – ${percent}%`;
  resultArea.setAttribute('aria-live', 'assertive');
  if (!resultArea.hasAttribute('tabindex')) resultArea.setAttribute('tabindex','-1');
  resultArea.focus();
    // Done muting; container is no longer busy (we leave aria-live off in the submitted state)
  if (qc) qc.setAttribute('aria-busy', 'false');

  // NEW: per-domain breakdown
   const rows = computeDomainStats();
  renderDomainBreakdown(rows);
  // Enable the Show/Hide breakdown toggle after results exist
  const domainBtn = document.getElementById('domainToggleBtn');
  const domainPanel = document.getElementById('domainBreakdown');
  if (domainBtn && domainPanel) {
    domainBtn.disabled = false;
    // Start collapsed so SRs don't read the table until requested
    setDomainBreakdownState(false);
  }


  // Optional: freeze nav in review state so folks don't expect to keep navigating
  document.getElementById('prevBtn').disabled = true;
  document.getElementById('nextBtn').disabled = true;
}

function startQuiz() {
  if (!quizState.questions.length) return;
  quizState.started = true;
  quizState.currentIndex = 0;
  if (quizState.shuffleMode) shuffleArray(quizState.questions);

  startTimer();
  renderQuestion();
}

function retryQuiz() {
  quizState.started = true;
  quizState.currentIndex = 0;
  if (quizState.shuffleMode) shuffleArray(quizState.questions);

  resetInputs();
  startTimer();
  const qc = document.getElementById('quizContainer');
  if (qc) {
    qc.setAttribute('aria-live', 'polite');
    qc.removeAttribute('aria-busy');
  }

  const resultArea = document.getElementById('resultText');
  resultArea.textContent = 'Quiz has been reset. Click "Next" to begin again.';
  resultArea.setAttribute('aria-live', 'assertive');
  // Clear the domain breakdown on retry
  const host = document.getElementById('domainBreakdown');
  if (host) host.innerHTML = '';
  // Collapse and disable the toggle again until next submit
  const domainBtn = document.getElementById('domainToggleBtn');
  if (domainBtn) {
    domainBtn.disabled = true;
    setDomainBreakdownState(false);
  }

  // Unfreeze nav and reflect correct labels
  const prevBtn = document.getElementById('prevBtn');
  const nextBtn = document.getElementById('nextBtn');
  if (prevBtn) prevBtn.disabled = true;    // at first question
  if (nextBtn) nextBtn.disabled = false;

  renderQuestion(); // show the first question and reset labels
  window.scrollTo(0, 0);
}

// --- Initialization ---
document.addEventListener('DOMContentLoaded', async () => {
  const startBtn = document.getElementById('startBtn');
  const nextBtn = document.getElementById('nextBtn');
  if (startBtn) startBtn.disabled = true;
  if (nextBtn) nextBtn.disabled = true;

  // Keyboard shortcuts for navigation
  document.addEventListener('keydown', e => {
    if (e.altKey && e.shiftKey && e.code === 'KeyN') {
      e.preventDefault();
      document.getElementById('nextBtn').click();
    }
    if (e.altKey && e.shiftKey && e.code === 'KeyP') {
      e.preventDefault();
      document.getElementById('prevBtn').click();
    }
  });

  try {
    await loadQuizQuestions();
    if (startBtn) startBtn.disabled = false;
  } catch (error) {
    const resultArea = document.getElementById('resultText');
    if (resultArea) {
      resultArea.textContent = 'Quiz questions could not be loaded.';
      resultArea.setAttribute('aria-live', 'assertive');
    }
    console.error(error);
  }

  // Start button
  startBtn.addEventListener('click', () => {
quizState.shuffleMode = !!document.getElementById('shuffleMode')?.checked;
    startQuiz();
    startBtn.disabled = true;
    if (nextBtn) nextBtn.disabled = false;
  });

  // Prev button
  document.getElementById('prevBtn').addEventListener('click', () => {
    if (quizState.currentIndex > 0) {
      quizState.currentIndex--;
      renderQuestion();
    }
  });
  // Next / Submit button
  nextBtn.addEventListener('click', () => {
    if (!quizState.started) return;

    if (quizState.currentIndex === quizState.questions.length - 1) {
      if (confirmSubmit()) {
        submitQuiz();
      } else {
        const resultArea = document.getElementById('resultText');
        if (resultArea) {
          resultArea.textContent = 'Submission canceled.';
          resultArea.setAttribute('aria-live', 'polite');
        }
      }
    } else {
      quizState.currentIndex++;
      renderQuestion();
    }
  });
  // Optional dedicated Submit button (now that HTML has id="submitBtn")
  const submitBtn = document.getElementById('submitBtn');
  if (submitBtn) {
    submitBtn.addEventListener('click', e => {
      e.preventDefault();
      if (confirmSubmit()) submitQuiz();
    });
  }

  // Ensure pressing Enter in the form routes through confirm+submit
  const quizForm = document.getElementById('quizForm');
  if (quizForm) {
    quizForm.addEventListener('submit', e => {
      e.preventDefault();
      if (confirmSubmit()) submitQuiz();
    });
  }
  // Domain breakdown accordion setup
  const domainBtn = document.getElementById('domainToggleBtn');
  const domainPanel = document.getElementById('domainBreakdown');
  if (domainBtn && domainPanel) {
    // Baseline: collapsed and disabled until submit
    if (!domainBtn.hasAttribute('aria-expanded')) domainBtn.setAttribute('aria-expanded', 'false');
    domainPanel.hidden = true;
    domainPanel.setAttribute('aria-hidden', 'true');
    // Initialize label to match state
    setDomainBreakdownState(false);
    // Keep it disabled at load; submitQuiz will enable it
    domainBtn.disabled = true;
    // Toggle handler (capture + cancel so form-level submit hooks don't fire)
    domainBtn.addEventListener(
      'click',
      (e) => {
        // Nuke any form submit side-effects from orbit. It's the only way to be sure.
        e.preventDefault();
        e.stopPropagation();
        // Some libs stack multiple listeners on the same target
        if (e.stopImmediatePropagation) e.stopImmediatePropagation();
        const expanded = domainBtn.getAttribute('aria-expanded') === 'true';
        setDomainBreakdownState(!expanded);
        return false;
      },
      { capture: true }
    );
   }

  // Retry button
  const retryEl = document.getElementById('retryBtn');
  if (retryEl) retryEl.addEventListener('click', retryQuiz);
 });
