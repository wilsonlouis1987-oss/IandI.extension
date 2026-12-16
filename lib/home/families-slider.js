// Auto-rotating slider in the "Families" section.
// Moved unchanged from inline <script> #2 of the original index.html; it runs once in the browser.
export default function initFamiliesSlider() {
  var s = document.querySelectorAll('.fm-s'),
    d = document.querySelectorAll('.fm-d button'),
    i = 0,
    t,
    sl = document.querySelector('.fm-sl');
  if (!sl) return;
  function go(n) {
    i = (n + s.length) % s.length;
    s.forEach(function (e, k) {
      e.classList.toggle('on', k === i);
    });
    d.forEach(function (e, k) {
      e.classList.toggle('on', k === i);
    });
  }
  function run() {
    clearInterval(t);
    t = setInterval(function () {
      go(i + 1);
    }, 6000);
  }
  document.querySelector('.fm-p').onclick = function () {
    go(i - 1);
    run();
  };
  document.querySelector('.fm-x').onclick = function () {
    go(i + 1);
    run();
  };
  d.forEach(function (e, k) {
    e.onclick = function () {
      go(k);
      run();
    };
  });
  sl.addEventListener('mouseenter', function () {
    clearInterval(t);
  });
  sl.addEventListener('mouseleave', run);
  var sx = 0;
  sl.addEventListener(
    'touchstart',
    function (e) {
      sx = e.touches[0].clientX;
    },
    { passive: true },
  );
  sl.addEventListener('touchend', function (e) {
    var dx = e.changedTouches[0].clientX - sx;
    if (Math.abs(dx) > 40) {
      go(i + (dx < 0 ? 1 : -1));
      run();
    }
  });
  run();
}
