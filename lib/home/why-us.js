// Expanding "Why us" panels.
// Moved unchanged from inline <script> #4 of the original index.html; it runs once in the browser.
export default function initWhyUs() {
  var ul = document.querySelector('.why ul');
  if (!ul) return;
  var D = [
    {
      t: '15+ years of BIM experience',
      p: "Our Founder and BIM Manager, Wilson Louis, brings 15+ years in BIM management, architectural and structural coordination, engineering documentation and digital construction support, and leads the company's technical direction.",
      c: [
        'BIM management',
        'BEP development',
        'CDE workflows',
        'BIM standards',
        'Model coordination',
        'Shop drawings',
      ],
    },
    {
      t: 'Over two years of project delivery',
      p: 'More than two years of company service, from our first BIM project, the Qatar Post Office, to work across Qatar, Saudi Arabia, Belgium, the US and India.',
      c: ['Qatar', 'Saudi Arabia', 'Belgium', 'United States', 'India', '11 selected projects'],
    },
    {
      t: 'Civil engineering and BIM modeling',
      p: 'Our Managing Partner, Irfana Asharaf, is a civil engineer and BIM engineer with more than five years of BIM modeling experience, and a former Assistant Professor at TKM Institute of Technology, Kollam. She turns engineering designs into coordinated, buildable BIM models.',
      c: ['Civil engineering', 'BIM modeling', 'Technical documentation'],
    },
    {
      t: 'Founder-led technical coordination',
      p: 'The founder leads the technical direction and helps project teams coordinate disciplines and improve the quality of project information, so decisions are made early and clearly.',
      c: ['Discipline coordination', 'Information quality', 'Technical direction'],
    },
    {
      t: 'Support across every discipline',
      p: 'One team and one standard across the disciplines a building needs, from the first model to coordinated drawings.',
      c: [
        'Architectural',
        'Structural & steel',
        'Facade',
        'MEP coordination',
        'Interior design',
        'Interior fit-out',
      ],
      a: 1,
    },
    {
      t: 'Clear, coordinated documentation',
      p: 'Drawings are issued from the coordinated model, so installers and contractors can build from them without guessing.',
      c: ['Plans', 'Elevations', 'Sections', 'Shop drawings', 'Schedules'],
    },
    {
      t: 'Practical BIM workflows',
      p: 'Workflows are built around real project requirements: BIM Execution Plans, CDE workflows and BIM standards, with custom Revit, Dynamo and Python tools that remove repetitive manual work.',
      c: ['BIM Execution Plan', 'CDE', 'Revit', 'Dynamo', 'Python'],
    },
    {
      t: 'Accuracy, coordination, reliable delivery',
      p: 'From the first BIM Execution Plan to the final as-built drawing, every service is held to the same care for accuracy, coordination and delivery.',
      c: ['LOD 100 to 500', 'Coordination', 'As-built'],
    },
  ];
  var rm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var back = document.createElement('div');
  back.className = 'wy-back';
  back.hidden = true;
  var card = document.createElement('div');
  card.className = 'wy-card';
  card.hidden = true;
  card.setAttribute('role', 'dialog');
  card.setAttribute('aria-modal', 'true');
  card.setAttribute('aria-labelledby', 'wy-t');
  card.innerHTML =
    '<button type="button" class="wy-x" aria-label="Close">&times;</button><span class="wy-num"></span><h4 id="wy-t"></h4><p class="wy-p"></p><ul class="wy-chips"></ul><a class="wy-a" href="#services">See our services</a>';
  document.body.appendChild(back);
  document.body.appendChild(card);
  var cur = -1,
    btn = null,
    timer = 0,
    token = 0;
  var $ = function (s) {
    return card.querySelector(s);
  };
  function stopAnims() {
    try {
      card.getAnimations().forEach(function (a) {
        a.cancel();
      });
    } catch (e) {}
  }
  function hold(on) {
    window.__rgHold = !!on;
  }
  function from(b) {
    var r = b.getBoundingClientRect(),
      c = card.getBoundingClientRect();
    return {
      dx: r.left + r.width / 2 - (c.left + c.width / 2),
      dy: r.top + r.height / 2 - (c.top + c.height / 2),
      s: Math.max(0.12, r.width / c.width),
    };
  }
  function hardReset() {
    token++;
    clearTimeout(timer);
    stopAnims();
    card.hidden = true;
    back.hidden = true;
    back.classList.remove('show');
    card.classList.remove('show');
    if (btn) btn.classList.remove('on');
    cur = -1;
    hold(false);
  }
  function open(i, b) {
    hardReset();
    var my = ++token;
    cur = i;
    btn = b;
    b.classList.add('on');
    hold(true);
    var d = D[i];
    $('.wy-num').textContent = '0' + (i + 1);
    $('#wy-t').textContent = d.t;
    $('.wy-p').textContent = d.p;
    $('.wy-chips').innerHTML = d.c
      .map(function (x) {
        return '<li>' + x + '</li>';
      })
      .join('');
    $('.wy-a').style.display = d.a ? 'inline-block' : 'none';
    card.querySelectorAll('.wy-num,h4,.wy-p,.wy-chips,.wy-a').forEach(function (e, k) {
      e.style.animationDelay = 0.16 + k * 0.07 + 's';
    });
    back.hidden = false;
    card.hidden = false;
    card.scrollTop = 0;
    requestAnimationFrame(function () {
      if (my !== token) return;
      back.classList.add('show');
      card.classList.add('show');
      if (!rm) {
        var f = from(b);
        card.animate(
          [
            { transform: 'translate(' + f.dx + 'px,' + f.dy + 'px) scale(' + f.s + ')', opacity: 0 },
            { transform: 'translate(0,0) scale(1.02)', opacity: 1, offset: 0.8 },
            { transform: 'none', opacity: 1 },
          ],
          { duration: 560, easing: 'cubic-bezier(.2,.85,.25,1)' },
        );
      }
      try {
        card.querySelector('.wy-x').focus({ preventScroll: true });
      } catch (e) {}
    });
  }
  function close() {
    if (cur < 0) return;
    var b = btn,
      my = ++token;
    stopAnims();
    back.classList.remove('show');
    var fin = function () {
      if (my !== token) return;
      clearTimeout(timer);
      stopAnims();
      card.hidden = true;
      back.hidden = true;
      card.classList.remove('show');
      b.classList.remove('on');
      cur = -1;
      hold(false);
      try {
        b.focus({ preventScroll: true });
      } catch (e) {}
    };
    if (rm) {
      fin();
      return;
    }
    var f = from(b);
    card.animate(
      [
        { transform: 'none', opacity: 1 },
        { transform: 'translate(' + f.dx + 'px,' + f.dy + 'px) scale(' + f.s + ')', opacity: 0 },
      ],
      { duration: 400, easing: 'cubic-bezier(.6,0,.8,.4)', fill: 'forwards' },
    );
    timer = setTimeout(fin, 440);
  }
  [].slice.call(ul.children).forEach(function (li, i) {
    var tx = li.textContent.trim();
    li.textContent = '';
    var b = document.createElement('button');
    b.type = 'button';
    b.className = 'wy-b';
    b.setAttribute('aria-haspopup', 'dialog');
    b.innerHTML =
      '<span class="wy-bn">0' +
      (i + 1) +
      '</span><span class="wy-bl"></span><span class="wy-bp" aria-hidden="true"></span>';
    b.querySelector('.wy-bl').textContent = tx;
    b.addEventListener('click', function () {
      if (cur === i && !card.hidden) {
        close();
      } else {
        open(i, b);
      }
    });
    li.appendChild(b);
  });
  back.addEventListener('click', close);
  card.querySelector('.wy-x').addEventListener('click', close);
  card.querySelector('.wy-a').addEventListener('click', function () {
    hardReset();
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && cur > -1) close();
  });
  document.addEventListener('visibilitychange', function () {
    if (document.hidden && cur > -1) hardReset();
  });
}
