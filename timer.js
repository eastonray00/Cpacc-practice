let countdown;
function formatTime(totalSeconds) {
  return `${String(Math.floor(totalSeconds / 60)).padStart(2, '0')}:${String(totalSeconds % 60).padStart(2, '0')}`;
}
function stopTimer() { clearInterval(countdown); }
function startTimer() {
  stopTimer();
  const deadline = Date.now() + 120 * 60 * 1000;
  const display = document.getElementById('timerDisplay');
  display.textContent = formatTime(120 * 60);
  countdown = setInterval(() => {
    const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    display.textContent = seconds ? formatTime(seconds) : 'Practice time has ended. Submit when you are ready.';
    if (!seconds) stopTimer();
  }, 1000);
}
