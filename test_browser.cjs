// Optional end-to-end check: requires Playwright and Chromium.
const { chromium } = require('playwright');
const { spawn, execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const temporary = fs.mkdtempSync(path.join(os.tmpdir(), 'cpacc-browser-'));
  const database = path.join(temporary, 'test.sqlite3');
  execFileSync(process.env.QUIZ_PYTHON || 'python', ['-c',
    "import sys; from application import create_app, set_instructor; app=create_app({'DATABASE':sys.argv[1]}); set_instructor(app.extensions['records'], 'teacher', 'browser test password')", database]);
  const child = spawn(process.env.QUIZ_PYTHON || 'python', ['server.py', '--port', '8765', '--database', path.join(temporary, 'test.sqlite3')]);
  let browser;
  try {
    await new Promise((resolve, reject) => {
      child.stdout.once('data', resolve);
      child.once('error', reject);
      child.once('exit', code => reject(new Error(`Server exited: ${code}`)));
    });
    browser = await chromium.launch({ headless: true, ...(process.env.QUIZ_BROWSER_CHANNEL ? { channel: process.env.QUIZ_BROWSER_CHANNEL } : {}) });
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('dialog', dialog => dialog.accept());
    await page.goto('http://127.0.0.1:8765/quizzes/cpacc-final');
    await page.waitForFunction(() => !document.getElementById('startBtn').disabled);
    assert.equal(await page.locator('.correct-answer').count(), 0);
    await page.locator('#studentName').fill('Browser Test');
    await page.locator('#studentId').fill('TEST-ONLY');
    await page.locator('#startBtn').click();
    await page.waitForFunction(() => !document.getElementById('submitBtn').disabled);
    await page.keyboard.press('Alt+Shift+N');
    await page.waitForFunction(() => document.activeElement === document.querySelector('#q1 legend'));
    await page.keyboard.press('Alt+Shift+P');
    await page.locator('#submitBtn').click();
    await page.waitForFunction(() => document.getElementById('resultText').textContent.startsWith('FAIL'));
    await page.locator('#domainToggleBtn').click();
    assert.equal(await page.locator('#domainBreakdown').isVisible(), true);
    const firstLink = await page.locator('#receiptLink').getAttribute('href');
    await page.locator('#shuffleMode').check();
    await page.locator('#retryBtn').click();
    await page.waitForFunction(() => !document.getElementById('submitBtn').disabled);
    // Use the source bank only in this test to select precisely 80 correct answers.
    const source = fs.readFileSync('CPACC_Quiz_Accessible-3.html', 'utf8');
    await page.evaluate(source => {
      const bank = new DOMParser().parseFromString(source, 'text/html');
      [...bank.querySelectorAll('#quizContainer fieldset')].slice(0, 80).forEach(fs => {
        const correct = fs.querySelector('.correct-answer').textContent.replace('Correct answer:', '').trim();
        const label = [...fs.querySelectorAll('label')].find(label => label.textContent.trim() === correct);
        document.getElementById(label.querySelector('input').id).checked = true;
      });
    }, source);
    await page.route('**/api/attempts/*/submit', route => route.abort());
    await page.locator('#submitBtn').click();
    await page.locator('#saveRetryBtn').waitFor({ state: 'visible' });
    assert.equal(await page.locator('#retryBtn').isDisabled(), true);
    await page.reload();
    await page.locator('#saveRetryBtn').waitFor({ state: 'visible' });
    await page.unroute('**/api/attempts/*/submit');
    await page.locator('#saveRetryBtn').click();
    await page.waitForFunction(() => document.getElementById('resultText').textContent.startsWith('PASS'));
    const receiptLink = await page.locator('#receiptLink').getAttribute('href');
    assert.notEqual(firstLink, receiptLink);
    const receipt = await (await page.request.get('http://127.0.0.1:8765' + receiptLink + '.json')).json();
    assert.equal(receipt.correct, 80);
    assert.equal(receipt.passed, true);
    await page.goto('http://127.0.0.1:8765' + receiptLink);
    assert.match(await page.locator('main').textContent(), /Browser Test/);
    await page.setViewportSize({ width: 390, height: 844 });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true);
    await page.goto('http://127.0.0.1:8765/instructor');
    await page.getByLabel('Username', { exact: true }).fill('teacher');
    await page.getByLabel('Password', { exact: true }).fill('browser test password');
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await page.getByRole('heading', { name: 'Instructor gradebook', exact: true }).waitFor();
    assert.equal(await page.getByRole('link', { name: /View receipt/ }).count(), 2);
    await page.getByLabel('Student name or ID contains').fill('TEST-ONLY');
    await page.getByLabel('Result', { exact: true }).selectOption('pass');
    await page.getByRole('button', { name: 'Search grades' }).click();
    assert.equal(await page.getByRole('link', { name: /View receipt/ }).count(), 1);
    const exportURL = await page.getByRole('link', { name: 'Download CSV of all matching attempts' }).getAttribute('href');
    const exported = await page.request.get('http://127.0.0.1:8765' + exportURL);
    assert.match(await exported.text(), /Browser Test/);
    await page.getByRole('button', { name: 'Sign out' }).click();
    await page.goto('http://127.0.0.1:8765/instructor');
    await page.getByRole('heading', { name: 'Instructor sign in' }).waitFor();
    assert.deepEqual(errors, []);
    console.log('Browser checks passed: quiz, save recovery, receipt, instructor login, search/filter, export and logout.');
  } finally {
    if (browser) await browser.close();
    child.kill();
    await new Promise(resolve => child.exitCode !== null ? resolve() : child.once('exit', resolve));
    fs.rmSync(temporary, { recursive: true, force: true });
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
