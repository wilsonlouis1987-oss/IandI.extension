// Hides the floating call button while the contact section or footer is on screen.
// Moved unchanged from inline <script> #6 of the original index.html; it runs once in the browser.
export default function initFloatingCall() {
  var f = document.querySelector('.fcall');
  if (!f || !('IntersectionObserver' in window)) return;
  var seen = new Set();
  var io = new IntersectionObserver(
    function (es) {
      es.forEach(function (e) {
        if (e.isIntersecting) seen.add(e.target);
        else seen.delete(e.target);
      });
      f.classList.toggle('away', seen.size > 0);
    },
    { threshold: 0 },
  );
  ['contact'].forEach(function (id) {
    var el = document.getElementById(id);
    if (el) io.observe(el);
  });
  var ft = document.querySelector('footer');
  if (ft) io.observe(ft);
}
