import { PROJECTS } from './projects-data';
import { smallImage } from './small-image';

// Project gallery, project/gallery modal, LOD explorer, scroll reveals and the enquiry form.
// From inline <script> #1 of the original index.html; it runs once in the browser.
const esc = (x) =>
  String(x).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
// How wide a tile is drawn (.slot in app/home.css): the browser picks the small picture that fits the screen.
const TILE = '(min-width: 1318px) 290px, (min-width: 864px) 22vw, 190px';
// One project tile. components/home/Projects.jsx puts the tiles in the page when the site is built, so search
// engines see them; the project viewer's row of related projects is made here.
export const tileHTML = (p, i) =>
  `<div class="slot" data-cat="${p.cat}" data-i="${i}"><button type="button" class="card3" data-i="${i}" aria-label="Open project: ${esc(p.t)}"><span class="sh"></span><span class="er"></span><span class="eb"></span><span class="fc${p.fit ? ' ' + p.fit : ''}"><img src="${smallImage(p.img, 480)}" srcset="${smallImage(p.img, 480)} 480w, ${smallImage(p.img, 960)} 960w" sizes="${TILE}" alt="" loading="lazy"></span></button><p class="cap3"><b>${esc(p.t)}</b>${esc(p.k)}</p></div>`;

export default function initProjects() {
  const PJ = PROJECTS;
  // Each part below runs only when its section is on the page: pages show different sections.
  if (document.getElementById('c3t')) {
    const c3t = document.getElementById('c3t'),
      c3 = document.getElementById('c3');
    // drag to scroll (mouse)
    const dragify = (el) => {
      let down = false,
        x0 = 0,
        s0 = 0,
        moved = 0;
      el.addEventListener('pointerdown', (e) => {
        if (e.pointerType !== 'mouse') return;
        down = true;
        moved = 0;
        x0 = e.clientX;
        s0 = el.scrollLeft;
      });
      window.addEventListener('pointermove', (e) => {
        if (!down) return;
        const dx = e.clientX - x0;
        moved = Math.max(moved, Math.abs(dx));
        if (moved > 4) {
          el.classList.add('drag');
          el.scrollLeft = s0 - dx;
        }
      });
      window.addEventListener('pointerup', () => {
        if (!down) return;
        down = false;
        setTimeout(() => el.classList.remove('drag'), 0);
        el.dataset.moved = moved;
      });
      el.addEventListener(
        'click',
        (e) => {
          if (+el.dataset.moved > 6) {
            e.stopPropagation();
            e.preventDefault();
            el.dataset.moved = 0;
          }
        },
        true,
      );
    };
    dragify(c3);
    const step = () => c3.querySelector('.slot:not([hidden])')?.getBoundingClientRect().width * 0.84 || 240;
    document
      .getElementById('c3prev')
      .addEventListener('click', () => c3.scrollBy({ left: -step(), behavior: 'smooth' }));
    document
      .getElementById('c3next')
      .addEventListener('click', () => c3.scrollBy({ left: step(), behavior: 'smooth' }));
    // filters
    const fb = [...document.querySelectorAll('.pfil button')];
    fb.forEach((b) =>
      b.addEventListener('click', () => {
        fb.forEach((x) => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
        c3t.querySelectorAll('.slot').forEach((sl) => {
          sl.hidden = !(b.dataset.f === 'all' || sl.dataset.cat === b.dataset.f);
        });
        c3.scrollTo({ left: 0 });
      }),
    );
    // modal
    const pm = document.getElementById('pm'),
      pmimg = document.getElementById('pmimg'),
      pms = document.getElementById('pms');
    // The photo, and the same photo blurred behind it to fill the rest of the frame.
    const showImg = (src) => {
      pmimg.src = src;
      pmimg.parentNode.style.setProperty('--pmbg', `url("${src}")`);
    };
    const calm3 = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let lastFocus = null;
    const fill = (i) => {
      const p = PJ[i];
      document.getElementById('pmk').textContent = p.k;
      document.getElementById('pmt').textContent = p.t;
      document.getElementById('pmd').textContent = p.d;
      document.getElementById('pmsoon').hidden = !p.soon;
      document.getElementById('pmtags').innerHTML = p.tags.map((t) => `<li>${esc(t)}</li>`).join('');
      document.getElementById('pmspec').innerHTML = p.sp
        .map((r) => `<div><dt>${esc(r[0])}</dt><dd>${esc(r[1])}</dd></div>`)
        .join('');
      const pmg = document.getElementById('pmg');
      pmg.hidden = !p.gif;
      document.getElementById('pmgimg').src = p.gif || '';
      document.getElementById('pmgcap').textContent = p.gifcap || '';
      showImg(p.g[0]);
      pmimg.alt = p.t;
      const th = document.getElementById('pmth');
      th.innerHTML =
        p.g.length > 1
          ? p.g
              .map(
                (g, k) =>
                  `<button type="button" aria-label="Image ${k + 1} of ${p.g.length}" aria-pressed="${k === 0}"><img src="${g}" alt=""></button>`,
              )
              .join('')
          : '';
      th.querySelectorAll('button').forEach((b, k) =>
        b.addEventListener('click', () => {
          showImg(p.g[k]);
          th.querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', x === b));
        }),
      );
      const rel = PJ.map((q, j) => [q, j]).filter(([q, j]) => j !== i);
      const rt = document.getElementById('c3rt');
      rt.innerHTML = rel.map(([q, j]) => tileHTML(q, j)).join('');
      rt.querySelectorAll('.card3').forEach((c) => c.addEventListener('click', () => openP(+c.dataset.i, c)));
      pms.scrollTop = 0;
      document.getElementById('c3r').scrollLeft = 0;
      // re-run entrance animation
      pm.querySelectorAll('.pmb>*').forEach((el) => {
        el.style.animation = 'none';
        void el.offsetWidth;
        el.style.animation = '';
      });
    };
    const openP = (i, card) => {
      const inModal = !pm.hidden;
      if (!inModal) lastFocus = card;
      const p = PJ[i];
      const showModal = () => {
        fill(i);
        if (pm.hidden) {
          pm.hidden = false;
          document.body.classList.add('pmopen');
        }
        document.getElementById('pmx').focus({ preventScroll: true });
      };
      if (calm3 || !card) {
        showModal();
        return;
      }
      const slotR = card.getBoundingClientRect ? card.getBoundingClientRect() : null;
      const face = card.querySelector('.fc');
      const r = card.parentElement.getBoundingClientRect();
      const s = card.offsetWidth;
      const fly = document.createElement('figure');
      fly.className = 'fly';
      fly.innerHTML = `<img src="${p.img}" alt="">`;
      const x0 = r.left + (r.width - s) / 2,
        y0 = r.top + card.offsetTop;
      Object.assign(fly.style, { left: x0 + 'px', top: y0 + 'px', width: s + 'px', height: s + 'px' });
      document.body.appendChild(fly);
      card.style.visibility = 'hidden';
      const barH = 65,
        W = window.innerWidth,
        H = Math.min(window.innerHeight * (W < 640 ? 0.52 : 0.66), 680);
      const anim = fly.animate(
        [
          {
            left: x0 + 'px',
            top: y0 + 'px',
            width: s + 'px',
            height: s + 'px',
            transform: 'perspective(1300px) rotateX(56deg) rotateZ(-40deg)',
          },
          {
            left: x0 - 10 + 'px',
            top: y0 - 60 + 'px',
            width: s + 'px',
            height: s + 'px',
            transform: 'perspective(1300px) rotateX(0deg) rotateZ(0deg) scale(1.08)',
            offset: 0.45,
          },
          {
            left: '0px',
            top: barH + 'px',
            width: W + 'px',
            height: H + 'px',
            transform: 'perspective(1300px) rotateX(0deg) rotateZ(0deg)',
          },
        ],
        { duration: 1050, easing: 'cubic-bezier(.65,0,.25,1)', fill: 'forwards' },
      );
      anim.onfinish = () => {
        showModal();
        requestAnimationFrame(() => {
          fly.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 300, fill: 'forwards' }).onfinish = () =>
            fly.remove();
        });
        card.style.visibility = '';
      };
    };
    c3t.querySelectorAll('.card3').forEach((c) => c.addEventListener('click', () => openP(+c.dataset.i, c)));
    const closeP = () => {
      pm.hidden = true;
      document.body.classList.remove('pmopen');
      lastFocus?.focus({ preventScroll: true });
    };
    document.getElementById('pmx').addEventListener('click', closeP);
    document.getElementById('pmenq').addEventListener('click', () => closeP());
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !pm.hidden) closeP();
    });
    dragify(document.getElementById('c3r'));
  }

  if (document.getElementById('lxs')) {
    // ===== LOD viewer =====
    const LX = [
      {
        n: '100',
        t: 'Conceptual massing',
        st: 'Pre-design',
        g: 'Basic 3D masses and blocks only. No wall thicknesses, windows or roof details yet.',
        i: 'Approximate building area, volume, height, orientation and location.',
        u: ['Feasibility studies', 'Site massing', 'Solar and shadow studies', 'Early cost per sq ft'],
      },
      {
        n: '200',
        t: 'Schematic design',
        st: 'Approximate geometry',
        g: 'Generic placeholders for walls, floors, roofs, domes and window openings, with approximate sizes, shapes and locations.',
        i: 'Approximate quantities, structural grid layouts, spatial relationships and general system types.',
        u: ['Schematic presentations', 'Early clash and space checks', 'Elemental cost estimates'],
      },
      {
        n: '300',
        t: 'Detailed design',
        st: 'Precise geometry',
        g: 'Exact assemblies with accurate dimensions, shapes and locations: window mullions, cornices, columns, roof slopes and structural members.',
        i: 'Precise materials, structural properties and quantities measured straight from the model, without relying on 2D notes.',
        u: ['Plans, elevations and sections', 'MEP and structural clash detection', 'Accurate BOQ take-offs'],
        x: 'Between LOD 300 and LOD 400 sits LOD 350: the same precise model with the interfaces between systems added, such as where ducts pass through beams, for coordination and clash detection.',
      },
      {
        n: '400',
        t: 'Fabrication & assembly',
        st: 'Construction stage',
        g: 'Construction-ready model with complete detailing, assemblies, connections, joints, flashing, fasteners and installation clearances.',
        i: 'Manufacturer specifications, fabrication tolerances, assembly sequences and shop drawing data.',
        u: ['Off-site prefabrication', 'CNC manufacturing', 'Shop drawings', 'Installation sequencing'],
      },
      {
        n: '500',
        t: 'As-built & facility management',
        st: 'Operations stage',
        g: 'Field-verified model that matches the finished building in size, shape, location and finishes.',
        i: 'Real asset data: serial numbers, warranties, O&M manuals, commissioning dates and MEP asset tags.',
        u: ['Facility management', 'Lifecycle maintenance', 'Renovations', 'Digital twin'],
      },
    ];
    const lxs = document.getElementById('lxs'),
      lxt = document.getElementById('lxt'),
      lxd = document.getElementById('lxd');
    const lxi = [...lxs.querySelectorAll('.lxi')];
    lxt.insertAdjacentHTML(
      'beforeend',
      LX.map(
        (l, k) =>
          `<button type="button" role="tab" id="lxtab${k}" aria-controls="lxd" aria-selected="${k === 0}" tabindex="${k === 0 ? 0 : -1}"><b>${l.n}</b><small>${l.t}</small></button>`,
      ).join(''),
    );
    const lxb = [...lxt.querySelectorAll('button')];
    let lxk = 0;
    const lxShow = (k, focus) => {
      lxk = Math.max(0, Math.min(LX.length - 1, k));
      const l = LX[lxk];
      lxi.forEach((im, j) => im.classList.toggle('on', j === lxk));
      lxb.forEach((b, j) => {
        b.setAttribute('aria-selected', j === lxk);
        b.tabIndex = j === lxk ? 0 : -1;
      });
      if (focus) lxb[lxk].focus();
      document.getElementById('lxfill').style.width = ((lxk + 1) / LX.length) * 100 + '%';
      document.getElementById('lxchip').textContent = `LOD ${l.n} · ${l.t}`;
      document.getElementById('lxn').textContent = `0${lxk + 1} / 0${LX.length}`;
      document.getElementById('lxp').disabled = lxk === 0;
      document.getElementById('lxnx').disabled = lxk === LX.length - 1;
      lxd.setAttribute('aria-labelledby', 'lxtab' + lxk);
      lxd.innerHTML = `<p class="lxk">${l.st}</p><h3>LOD <em>${l.n}</em></h3><p class="lxst">${esc(l.t)}</p><div class="lxr"><h4>Visual geometry</h4><p>${esc(l.g)}</p></div><div class="lxr"><h4>Information included</h4><p>${esc(l.i)}</p></div><div class="lxr"><h4>Primary uses</h4><ul class="lxu">${l.u.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>${l.x ? `<div class="lxr"><h4>LOD 350</h4><p>${esc(l.x)}</p></div>` : ''}`;
    };
    lxb.forEach((b, k) => b.addEventListener('click', () => lxShow(k)));
    lxt.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        lxShow(lxk + 1, true);
      }
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        lxShow(lxk - 1, true);
      }
    });
    document.getElementById('lxp').addEventListener('click', () => lxShow(lxk - 1));
    document.getElementById('lxnx').addEventListener('click', () => lxShow(lxk + 1));
    let lx0 = null;
    lxs.addEventListener('pointerdown', (e) => {
      if (e.target.closest('button')) return;
      lx0 = e.clientX;
    });
    lxs.addEventListener('pointerup', (e) => {
      if (lx0 === null) return;
      const dx = e.clientX - lx0;
      lx0 = null;
      if (Math.abs(dx) > 40) lxShow(lxk + (dx < 0 ? 1 : -1));
    });
    lxs.addEventListener('pointercancel', () => {
      lx0 = null;
    });
    lxShow(0);
  }
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if ('IntersectionObserver' in window && !reduce) {
    const els = document.querySelectorAll(
      '.head, .art, .wt, .disc, .auto, .code, .step, .qa, .person, .lv, .pgal figure, .alsog div, .why, .intro > *',
    );
    // Only what is still below the screen fades in: on a slow connection people are already reading the rest.
    els.forEach((e) => e.getBoundingClientRect().top > innerHeight && e.classList.add('rv'));
    const io = new IntersectionObserver(
      (es) =>
        es.forEach((en) => {
          if (en.isIntersecting) {
            en.target.classList.add('in');
            io.unobserve(en.target);
          }
        }),
      { rootMargin: '0px 0px -8% 0px' },
    );
    els.forEach((e) => io.observe(e));
    const nums = document.querySelectorAll('[data-n]');
    const co = new IntersectionObserver(
      (es) =>
        es.forEach((en) => {
          if (!en.isIntersecting) return;
          const el = en.target,
            n = +el.dataset.n,
            suf = el.dataset.s || '',
            t0 = performance.now();
          const step = (t) => {
            const k = Math.min(1, (t - t0) / 1400),
              v = Math.round(n * (1 - (1 - k) ** 3));
            el.textContent = v + suf;
            if (k < 1) requestAnimationFrame(step);
          };
          requestAnimationFrame(step);
          co.unobserve(el);
        }),
      { threshold: 0.6 },
    );
    nums.forEach((e) => co.observe(e));
  }

  const discs = [...document.querySelectorAll('.disc')];
  discs.forEach((d) =>
    d.addEventListener('toggle', () => {
      if (d.open)
        discs.forEach((o) => {
          if (o !== d && o.parentElement === d.parentElement) o.open = false;
        });
    }),
  );

  const levels = [
    [
      '100',
      'Concept',
      'A placeholder mass for approximate size and position.',
      'Early visualization and massing',
    ],
    [
      '200',
      'Approximate',
      'Generic elements with approximate size and location.',
      'Design development support',
    ],
    ['300', 'Precise', 'Exact member sizes, positions and quantities.', 'GA drawings, sections, take-offs'],
    [
      '350',
      'Interfaces',
      'Connections to other systems, such as MEP services.',
      'Clash review and coordination',
    ],
    [
      '400',
      'Fabrication',
      'Plates, bolts and details ready for the shop.',
      'Steel, precast, facade and MEP shop drawings',
    ],
    ['500', 'As-built', 'Verified against what was built on site.', 'As-built documentation'],
  ];
  const node = (L) => {
    let s = '<svg viewBox="0 0 160 120" aria-hidden="true">';
    if (L === 100) s += '<rect class="lm" x="40" y="22" width="80" height="80"/>';
    if (L === 200)
      s +=
        '<rect class="lg" x="54" y="14" width="18" height="96"/><rect class="lg" x="72" y="44" width="76" height="14"/>';
    if (L >= 300)
      s +=
        '<path class="lg" d="M48 14h30v6h-11v84h11v6H48v-6h11V20H48z"/><path class="lg" d="M78 40h70v5H78zM78 59h70v5H78zM84 45v14"/><path class="lt" d="M78 30h70M78 26v8M148 26v8"/>';
    if (L >= 350) s += '<rect class="ld" x="96" y="78" width="44" height="22" rx="3"/>';
    if (L >= 400)
      s +=
        '<rect class="lf" x="78" y="36" width="7" height="32"/><circle class="lb" cx="81.5" cy="42" r="2"/><circle class="lb" cx="81.5" cy="52" r="2"/><circle class="lb" cx="81.5" cy="62" r="2"/>';
    if (L === 500) s += '<path class="lc" d="M108 96l9 9 18-20"/>';
    return s + '</svg>';
  };
  (document.getElementById('lodrow') || {}).innerHTML = levels
    .map(
      (l) =>
        `<div class="lv">${node(+l[0])}<b>LOD ${l[0]}</b><h3>${l[1]}</h3><p>${l[2]}</p><p class="use">${l[3]}</p></div>`,
    )
    .join('');

  // Enquiry form: sends the enquiry to the store's server, which saves it in Supabase (table "enquiries").
  // If it cannot be sent (offline, server down), the visitor gets the text to copy and email instead.
  if (document.getElementById('fm')) {
    const ENQUIRY_URL = 'https://store.i-and-i-bim.com/api/enquiry';
    const fm = document.getElementById('fm'),
      er = document.getElementById('er'),
      dn = document.getElementById('dn'),
      dh = document.getElementById('dh'),
      dp = document.getElementById('dp'),
      tx = document.getElementById('tx'),
      sb = document.getElementById('sb'),
      cp = document.getElementById('cp');
    fm.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (sb.disabled) return;
      const v = (id) => document.getElementById(id).value.trim();
      if (!v('nm') || !v('ph') || !v('ms')) {
        er.textContent = 'Please add your name, a phone or email, and what you need.';
        return;
      }
      er.textContent = '';
      dn.classList.remove('on');
      tx.textContent = `Project enquiry: ${v('ty')}\n\nName: ${v('nm')}\nContact: ${v('ph')}\nCompany: ${v('co') || '-'}\nProject and location: ${v('st') || '-'}\n\n${v('ms')}`;
      sb.disabled = true;
      sb.textContent = 'Sending…';
      let sent = false;
      try {
        const res = await fetch(ENQUIRY_URL, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            name: v('nm'),
            contact: v('ph'),
            company: v('co'),
            service: v('ty'),
            project: v('st'),
            message: v('ms'),
            page: location.href,
            website: v('hp'),
          }),
        });
        sent = res.ok;
      } catch (err) {
        sent = false;
      }
      sb.disabled = false;
      sb.textContent = 'Send enquiry';
      dn.classList.toggle('sent', sent);
      if (sent) {
        dh.textContent = 'Thank you, your enquiry has been sent';
        dp.textContent = 'We will get back to you soon. For anything urgent, call 808 966 0777.';
        ['nm', 'ph', 'co', 'st', 'ms'].forEach((id) => (document.getElementById(id).value = ''));
      } else {
        dh.textContent = 'Your enquiry could not be sent';
        dp.innerHTML =
          'Please copy it and email it to <a href="mailto:info@i-and-i-bim.com?subject=Project%20enquiry">info@i-and-i-bim.com</a>, or call <a href="tel:+918089660777">808 966 0777</a> to talk it through.';
      }
      dn.classList.add('on');
      fm.dispatchEvent(new Event('enquiry-shown'));
    });
    cp.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(tx.textContent);
        cp.textContent = 'Copied';
      } catch (err) {
        cp.textContent = 'Select the text above to copy';
      }
      setTimeout(() => {
        cp.textContent = 'Copy enquiry';
      }, 2500);
    });
  }
}
