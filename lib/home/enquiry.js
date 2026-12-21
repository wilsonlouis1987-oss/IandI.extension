// Enquiry form: pop-up on phones, preselects the enquiry type from the button that opened it, also when
// that button was on another page. From inline <script> #7 of the original index.html; it runs once in the browser.
export default function initEnquiry() {
  var f = document.getElementById('fm'),
    b = document.getElementById('eqb'),
    bg = document.getElementById('eqbg'),
    x = document.getElementById('eqx'),
    ty = document.getElementById('ty');
  if (!f || !b) return;
  var mq = window.matchMedia('(max-width:640px)'),
    last = null;
  function open() {
    if (!mq.matches) {
      document.getElementById('nm').focus();
      return;
    }
    last = document.activeElement;
    f.classList.add('open');
    bg.hidden = false;
    document.body.classList.add('eqopen');
    f.scrollTop = 0;
    setTimeout(function () {
      x.focus({ preventScroll: true });
    }, 30);
  }
  function close() {
    f.classList.remove('open');
    bg.hidden = true;
    document.body.classList.remove('eqopen');
    if (last && last.focus) last.focus({ preventScroll: true });
  }
  window.__openEnquiry = open;
  // After sending, bring the result into view inside the phone pop-up.
  f.addEventListener('enquiry-shown', function () {
    var d = document.getElementById('dn');
    if (f.classList.contains('open') && d && d.classList.contains('on'))
      d.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  });
  b.addEventListener('click', open);
  x.addEventListener('click', close);
  bg.addEventListener('click', close);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && f.classList.contains('open')) close();
  });
  mq.addEventListener &&
    mq.addEventListener('change', function () {
      if (!mq.matches) close();
    });
  function pick(t) {
    t = t.toLowerCase();
    var best = null;
    [].forEach.call(ty.options, function (o) {
      var v = o.text.toLowerCase();
      if (!best && (t.indexOf(v) > -1 || v.indexOf(t) > -1)) best = o;
    });
    if (!best && t.indexOf('steel') > -1)
      best = [].filter.call(ty.options, function (o) {
        return /steel/i.test(o.text);
      })[0];
    if (!best && t.indexOf('interior') > -1) best = ty.options[0];
    if (best) ty.value = best.value;
  }
  function choose(t) {
    var m = t.match(/^Enquire about (.+)$/);
    if (m && !/this project/i.test(m[1])) pick(m[1]);
    if (/^Discuss your interior/.test(t)) pick('interior design');
  }
  document.querySelectorAll('a[href="#contact"]').forEach(function (a) {
    var t = a.textContent.trim();
    if (!/^(Enquire about|Discuss your interior|Start a project|Send an enquiry)/.test(t)) return;
    a.addEventListener('click', function (e) {
      choose(t);
      if (mq.matches) {
        e.preventDefault();
        open();
      }
    });
  });
  // The same buttons on other pages come here with ?about=<button text> (lib/home/page-links.js).
  var about = new URLSearchParams(location.search).get('about');
  if (about) {
    choose(about);
    if (mq.matches) open();
  }
}
