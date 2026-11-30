// timer.js
let countdown;

function formatTime(totalSeconds) {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

function startTimer() {
  clearInterval(countdown);
  let sec = 120 * 60;
  const liveRegion = document.getElementById("timerDisplay");
  liveRegion.setAttribute("role", "timer");
  liveRegion.removeAttribute("aria-live");
  liveRegion.textContent = formatTime(sec);

  countdown = setInterval(() => {
    liveRegion.textContent = formatTime(sec);

    if (sec === 10) {
      liveRegion.textContent = "Time’s almost up!";
      liveRegion.setAttribute("aria-live", "assertive");
      liveRegion.setAttribute("role", "alert");

      if (navigator.vibrate) navigator.vibrate([200, 100, 200]);

      setTimeout(() => {
        liveRegion.removeAttribute("aria-live");
        liveRegion.setAttribute("role", "timer");
        liveRegion.textContent = formatTime(sec);
      }, 1000);
    }

    sec--;
    if (sec < 0) {
      clearInterval(countdown);
      liveRegion.textContent = "Feed me rhrhrhr…";
      liveRegion.setAttribute("aria-live", "assertive");
      liveRegion.setAttribute("role", "alert");

      setTimeout(() => {
        liveRegion.textContent = "";
        liveRegion.removeAttribute("aria-live");
        liveRegion.setAttribute("role", "timer");
      }, 5000);
    }
  }, 1000);
}
