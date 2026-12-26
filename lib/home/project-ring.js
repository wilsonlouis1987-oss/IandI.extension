// Rotating 3D ring of project cards ("All projects").
// Moved unchanged from inline <script> #3 of the original index.html; it runs once in the browser.
export default function initProjectRing() {
  var rg = document.getElementById('rg'),
    sc = document.getElementById('rgs'),
    wd = document.getElementById('rgw'),
    lg = document.getElementById('rglogo'),
    hl = document.querySelector('.hlogo');
  if (hl) lg.src = hl.getAttribute('src');
  if (!rg || !sc) return;
  var src = [].slice.call(document.querySelectorAll('#c3t .card3'));
  if (!src.length) return;
  var items = src.map(function (b) {
    var im = b.querySelector('img');
    return {
      src: im && im.getAttribute('src'),
      t: (b.getAttribute('aria-label') || '').replace(/^Open project:\s*/, ''),
      b: b,
    };
  });
  var n = items.length,
    step = 360 / n,
    angle = 0,
    speed = 0,
    vel = 0,
    R = 800,
    drag = false,
    hover = false,
    paused = false,
    moved = 0,
    front = -1,
    anim = null,
    last = 0;
  var rm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var norm = function (a) {
    a = ((a % 360) + 360) % 360;
    return a > 180 ? a - 360 : a;
  };
  var cards = items.map(function (it, i) {
    var c = document.createElement('div');
    c.className = 'rg-c';
    c.setAttribute('role', 'button');
    c.setAttribute('aria-label', it.t);
    var im = document.createElement('img');
    im.src = it.src;
    im.alt = '';
    im.decoding = 'async';
    im.draggable = false;
    var sh = document.createElement('div');
    sh.className = 'rg-sh';
    c.appendChild(im);
    c.appendChild(sh);
    c.addEventListener('click', function () {
      if (moved > 6) return;
      var f = norm(i * step + angle);
      if (Math.abs(f) < step / 2 + 2) {
        it.b.click();
      } else {
        rotateTo(i);
      }
    });
    sc.appendChild(c);
    return { el: c, sh: sh };
  });
  var st = document.getElementById('rgstars');
  for (var k = 0; k < 34; k++) {
    var s = document.createElement('i');
    s.style.left = Math.random() * 100 + '%';
    s.style.top = Math.random() * 100 + '%';
    s.style.animationDelay = Math.random() * 5 + 's';
    s.style.opacity = 0.2 + Math.random() * 0.6;
    st.appendChild(s);
  }
  function layout() {
    var w = rg.clientWidth,
      cw = Math.round(Math.min(240, Math.max(120, w * 0.19))),
      ch = Math.round(cw * 0.72);
    R = Math.round((cw / (2 * Math.tan(Math.PI / n))) * 1.16);
    lg.style.width = Math.round(Math.min(330, Math.max(150, R * 0.62))) + 'px';
    cards.forEach(function (c, i) {
      var e = c.el.style;
      e.width = cw + 'px';
      e.height = ch + 'px';
      e.marginLeft = -cw / 2 + 'px';
      e.marginTop = -ch / 2 + 'px';
      e.transform = 'rotateY(' + i * step + 'deg) translateZ(' + R + 'px)';
    });
  }
  function setTitle(i) {
    document.getElementById('rgn').textContent = ('0' + (i + 1)).slice(-2) + ' / ' + ('0' + n).slice(-2);
    var t = document.getElementById('rgt');
    t.classList.remove('in');
    void t.offsetWidth;
    t.textContent = items[i].t;
    t.classList.add('in');
  }
  function render() {
    wd.style.transform = 'translateZ(' + -R + 'px) rotateX(-9deg)';
    sc.style.transform = 'rotateY(' + angle + 'deg)';
    var best = 0,
      bd = 999;
    cards.forEach(function (c, i) {
      var f = norm(i * step + angle),
        a = Math.abs(f),
        s = (1 + Math.cos((f * Math.PI) / 180)) / 2;
      c.sh.style.opacity = (Math.pow(1 - s, 0.75) * 0.8).toFixed(3);
      if (a < bd) {
        bd = a;
        best = i;
      }
    });
    if (best !== front) {
      front = best;
      setTitle(best);
    }
  }
  var ease = function (t) {
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  };
  function rotateTo(i) {
    var target = -i * step,
      d = norm(target - angle);
    anim = { from: angle, d: d, t0: performance.now(), dur: Math.min(1400, 500 + Math.abs(d) * 5) };
    vel = 0;
  }
  function frame(t) {
    if (window.__rgHold) {
      last = t;
      requestAnimationFrame(frame);
      return;
    }
    var dt = Math.min(0.05, (t - (last || t)) / 1000);
    last = t;
    if (anim) {
      var k = Math.min(1, (t - anim.t0) / anim.dur);
      angle = anim.from + anim.d * ease(k);
      if (k >= 1) anim = null;
    } else {
      var target = hover || drag || paused || rm ? 0 : 6;
      speed += (target - speed) * Math.min(1, dt * 2.5);
      if (!drag) {
        angle += (speed + vel) * dt;
        vel *= Math.pow(0.04, dt);
      }
    }
    if (!document.hidden) render();
    requestAnimationFrame(frame);
  }
  var lx = 0,
    lt = 0;
  rg.addEventListener('pointerdown', function (e) {
    drag = true;
    moved = 0;
    lx = e.clientX;
    lt = performance.now();
    anim = null;
    rg.classList.add('grab');
  });
  window.addEventListener('pointermove', function (e) {
    if (!drag) return;
    var dx = e.clientX - lx,
      now = performance.now(),
      dts = Math.max(0.001, (now - lt) / 1000);
    moved += Math.abs(dx);
    angle += dx * 0.28;
    vel = ((dx * 0.28) / dts) * 0.5;
    lx = e.clientX;
    lt = now;
  });
  window.addEventListener('pointerup', function () {
    if (!drag) return;
    drag = false;
    rg.classList.remove('grab');
    vel = Math.max(-240, Math.min(240, vel));
    setTimeout(function () {
      moved = 0;
    }, 0);
  });
  rg.addEventListener('mouseenter', function () {
    hover = true;
  });
  rg.addEventListener('mouseleave', function () {
    hover = false;
  });
  rg.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight') {
      rotateTo((front + 1) % n);
    }
    if (e.key === 'ArrowLeft') {
      rotateTo((front - 1 + n) % n);
    }
    if ((e.key === 'Enter' || e.key === ' ') && front > -1) {
      e.preventDefault();
      items[front].b.click();
    }
  });
  document.getElementById('rgp').onclick = function () {
    rotateTo((front - 1 + n) % n);
  };
  document.getElementById('rgx').onclick = function () {
    rotateTo((front + 1) % n);
  };
  var pp = document.getElementById('rgpp');
  pp.onclick = function () {
    paused = !paused;
    pp.setAttribute('aria-pressed', paused);
    pp.setAttribute('aria-label', paused ? 'Play rotation' : 'Pause rotation');
  };
  window.addEventListener('resize', layout);
  layout();
  render();
  requestAnimationFrame(frame);
}
