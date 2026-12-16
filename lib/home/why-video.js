// Full-screen "Why us" video player.
// Moved unchanged from inline <script> #5 of the original index.html; it runs once in the browser.
export default function initWhyVideo() {
  var b = document.getElementById('whyv'),
    b2 = document.getElementById('whyv2'),
    v = document.getElementById('whyvid'),
    o = document.getElementById('wzo'),
    im = document.getElementById('whyimg2');
  if (!b || !v || !o) return;
  if (im) im.src = v.getAttribute('poster') || '';
  document.body.appendChild(o);
  v.muted = true;
  v.defaultMuted = true;
  v.loop = false;
  v.addEventListener('volumechange', function () {
    if (!v.muted) {
      v.muted = true;
    }
  });
  var open = false;
  function openZ() {
    if (open) return;
    open = true;
    o.hidden = false;
    o.insertBefore(v, o.firstChild);
    v.muted = true;
    v.currentTime = 0;
    requestAnimationFrame(function () {
      o.classList.add('on');
    });
    var pr = v.play();
    if (pr && pr.catch) pr.catch(function () {});
    document.addEventListener('keydown', esc, true);
  }
  function closeZ() {
    if (!open) return;
    open = false;
    v.pause();
    o.classList.remove('on');
    document.removeEventListener('keydown', esc, true);
    setTimeout(function () {
      o.hidden = true;
      b.insertBefore(v, b.firstChild);
      v.currentTime = 0;
    }, 350);
  }
  function esc(e) {
    if (e.key === 'Escape') {
      e.stopImmediatePropagation();
      e.preventDefault();
      closeZ();
    }
  }
  b.addEventListener('click', openZ);
  if (b2) b2.addEventListener('click', openZ);
  v.addEventListener('click', function (e) {
    if (open) {
      e.stopPropagation();
      closeZ();
    }
  });
  o.addEventListener('click', closeZ);
  v.addEventListener('ended', closeZ);
  document.querySelectorAll('[data-stclose]').forEach(function (x) {
    x.addEventListener('click', closeZ);
  });
}
