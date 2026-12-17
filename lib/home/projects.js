import { PROJECTS } from './projects-data';

// Project gallery, project/gallery modal, tools store panel, tool search and the enquiry form text.
// Moved unchanged from inline <script> #1 of the original index.html; it runs once in the browser.
export default function initProjects() {
  const PJ = PROJECTS;
  const esc = (x) =>
    String(x).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const tileHTML = (p, i) =>
    `<div class="slot" data-cat="${p.cat}" data-i="${i}"><button type="button" class="card3" data-i="${i}" aria-label="Open project: ${esc(p.t)}"><span class="sh"></span><span class="er"></span><span class="eb"></span><span class="fc${p.fit ? ' ' + p.fit : ''}"><img src="${p.img}" alt="" loading="lazy"></span></button><p class="cap3"><b>${esc(p.t)}</b>${esc(p.k)}</p></div>`;
  const c3t = document.getElementById('c3t'),
    c3 = document.getElementById('c3');
  c3t.innerHTML = PJ.map(tileHTML).join('');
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
    pmimg.src = p.g[0];
    pmimg.alt = p.t;
    pmimg.className = p.fit === 'ct' || p.hero === 'ct' ? 'ct' : '';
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
        pmimg.src = p.g[k];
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
  // ===== Script store =====
  const SG = [
    {
      k: 'A',
      id: 'setup',
      t: 'Project setup & standards',
      n: [
        [
          'A01',
          'New project setup, ISO 19650',
          'Sets up worksets, view templates, views and sheets for a new project to ISO 19650 in one run.',
          'A01_SETUP_New_Project_ISO19650_Worksets_Templates_Views_Sheets.dyn',
          ['ISO 19650'],
        ],
        [
          'A02',
          'Project info, units & shared parameters',
          'Fills project information, units and shared parameters straight from Excel.',
          'A02_SETUP_Project_Info_Units_Shared_Parameters_From_Excel.dyn',
          ['Excel'],
        ],
        [
          'A03',
          'Levels from Excel',
          'Creates and renames levels and sets their elevations from an Excel list.',
          'A03_SETUP_Levels_Create_Rename_Elevations_From_Excel.dyn',
          ['Excel'],
        ],
        [
          'A04',
          'Plans for every level',
          'Creates floor, ceiling and area plans for each level from Excel.',
          'A04_SETUP_Floor_Ceiling_Area_Plans_Per_Level_From_Excel.dyn',
          ['Excel'],
        ],
        [
          'A05',
          'Schedules from Excel',
          'Builds door, window, room finish and sheet schedules from Excel.',
          'A05_SETUP_Door_Window_Room_Finish_Sheet_Schedules_From_Excel.dyn',
          ['Excel'],
        ],
        [
          'A06',
          'Project & dimension units',
          'Switches project and dimension units between mm, cm, m and feet-inches.',
          'A06_SETUP_Project_And_Dimension_Units_MM_CM_M_Feet_Inches.dyn',
          [],
        ],
        [
          'A07',
          'Revit colours & workspace',
          'Sets Revit colours, ribbon, properties, project browser and background.',
          'A07_SETUP_Revit_Colours_Ribbon_Properties_Project_Browser_Background.dyn',
          [],
        ],
        [
          'A08',
          'Client BIM requirements check',
          'Imports and checks client requirements: BEP, AIR, COBie, FM, MIDP and materials.',
          'A08_SETUP_Client_BIM_Requirements_BEP_AIR_COBie_FM_MIDP_Materials_Import_Setup_Check.dyn',
          ['ISO 19650', 'COBie'],
        ],
      ],
    },
    {
      k: 'B',
      id: 'model',
      t: 'Modeling & CAD to BIM',
      n: [
        [
          'B01',
          'Grids on wall centrelines',
          'Places grids along wall centrelines automatically.',
          'B01_MODEL_Grids_On_Wall_Centrelines.dyn',
          [],
        ],
        [
          'B02',
          'Walls from CAD double lines',
          'Turns CAD double lines into Revit walls.',
          'B02_MODEL_Walls_From_CAD_Double_Lines.dyn',
          ['CAD'],
        ],
        [
          'B03',
          'Doors from CAD swing arcs',
          'Reads door swing arcs in CAD and places Revit doors.',
          'B03_MODEL_Doors_From_CAD_Swing_Arcs.dyn',
          ['CAD'],
        ],
        [
          'B04',
          'Roof from lines or CAD',
          'Builds the roof from Revit lines or a CAD roof plan.',
          'B04_MODEL_Roof_From_Revit_Lines_Or_CAD_Roof_Plan.dyn',
          ['CAD'],
        ],
        [
          'B05',
          'CAD lines to walls with doors',
          'Converts CAD lines into walls and places the doors in one step.',
          'B05_MODEL_Line_To_Wall_CAD_To_Wall_With_Doors.dyn',
          ['CAD'],
        ],
        [
          'B06',
          'Wall layers from a section image',
          'Reads a wall section detail image and builds the wall type layers.',
          'B06_MODEL_Wall_Type_Layers_From_Section_Detail_Image.dyn',
          ['Image'],
        ],
        [
          'B07',
          '3D model from a plan image or PDF',
          'Builds walls, doors and windows from a plan image or PDF.',
          'B07_MODEL_3D_Walls_Doors_Windows_From_Plan_Image_Or_PDF.dyn',
          ['Image', 'PDF'],
        ],
        [
          'B08',
          'Shaft openings from X lines',
          'Cuts shaft openings wherever X lines are drawn, in Revit or CAD.',
          'B08_MODEL_Shaft_Openings_From_X_Lines_Revit_Or_CAD.dyn',
          ['CAD'],
        ],
        [
          'B09',
          'Slabs on the outer walls',
          'Creates slabs on the outer wall perimeter or from CAD, and copies them to levels.',
          'B09_MODEL_Slab_On_Outer_Wall_Perimeter_Or_CAD_Copy_To_Levels.dyn',
          ['CAD'],
        ],
        [
          'B10',
          'Floor tile pattern from an image',
          'Recreates a floor tile pattern from a reference image.',
          'B10_MODEL_Floor_Tile_Pattern_From_Image.dyn',
          ['Image'],
        ],
        [
          'B11',
          'Stairs from lines or CAD treads',
          'Builds stairs from Revit lines or CAD tread lines.',
          'B11_MODEL_Stairs_From_Revit_Lines_Or_CAD_Tread_Lines.dyn',
          ['CAD'],
        ],
        [
          'B12',
          'Columns & beams from grids',
          'Places structural columns and beams from plan grids or walls.',
          'B12_MODEL_Structural_Columns_Beams_From_Plan_Grids_Or_Walls.dyn',
          ['Structural'],
        ],
        [
          'B13',
          'Doors & windows clear of columns',
          'Moves doors and windows along the wall so they clear the columns.',
          'B13_MODEL_Doors_Windows_Clear_Of_Columns_Shift_Along_Wall.dyn',
          [],
        ],
      ],
    },
    {
      k: 'C',
      id: 'int',
      t: 'Interiors',
      n: [
        [
          'C01',
          'Room names, finishes & areas',
          'Sets room names, finishes and target areas from Excel.',
          'C01_INTERIOR_Room_Names_Finishes_Target_Area_From_Excel.dyn',
          ['Excel'],
        ],
        [
          'C02',
          'False ceilings & bulkheads',
          'Creates false ceilings and bulkheads room by room from CAD.',
          'C02_INTERIOR_False_Ceilings_Bulkheads_Per_Room_From_CAD.dyn',
          ['CAD'],
        ],
        [
          'C03',
          'Wall skirting',
          'Adds skirting to the inside and outside faces of walls.',
          'C03_INTERIOR_Wall_Skirting_Inside_Outside_Faces.dyn',
          [],
        ],
        [
          'C04',
          'Door & window marks by room',
          'Numbers doors and windows by room and tags them from Excel.',
          'C04_INTERIOR_Door_Window_Marks_By_Room_And_Tags_From_Excel.dyn',
          ['Excel'],
        ],
      ],
    },
    {
      k: 'D',
      id: 'dwg',
      t: 'Drawings, annotation & sheets',
      n: [
        [
          'D01',
          'Sheets & views from a drawing list',
          'Creates ISO 19650 sheets and views from an Excel drawing list.',
          'D01_DRAWINGS_ISO19650_Sheets_And_Views_From_Excel_Drawing_List.dyn',
          ['ISO 19650', 'Excel'],
        ],
        [
          'D02',
          'Each view on its own sheet',
          'Places every selected view on its own sheet.',
          'D02_DRAWINGS_Place_Each_View_On_Own_Sheet.dyn',
          [],
        ],
        [
          'D03',
          'RCP sheet with colour plan',
          'Builds the RCP sheet with a ceiling colour plan, legend and schedule.',
          'D03_DRAWINGS_RCP_Sheet_Ceiling_Colour_Plan_Legend_Schedule.dyn',
          [],
        ],
      ],
    },
  ];
  const ALL = SG.flatMap((g) => g.n.map((x) => ({ c: x[0], t: x[1], d: x[2], f: x[3], tg: x[4], g })));
  const stg = document.getElementById('stg');
  const cardH = (x) =>
    `<article class="sc" data-g="${x.g.id}" data-q="${esc((x.c + ' ' + x.t + ' ' + x.d + ' ' + x.tg.join(' ')).toLowerCase())}"><div class="scb"><div class="sct"><span class="scc">${x.c}</span><h3>${esc(x.t)}</h3></div><p>${esc(x.d)}</p><code class="scf">${esc(x.f)}</code><div class="scr"><span class="sctg">Dynamo${x.tg.map((t) => ' · ' + esc(t)).join('')}</span><button type="button" data-buy="${x.c}"><svg aria-hidden="true"><use href="#ic-bag"/></svg>Buy</button></div></div></article>`;
  stg.innerHTML =
    SG.map(
      (g) =>
        `<section class="sgp" data-g="${g.id}"><div class="sgh"><div><span class="sgk">${g.k}</span><h3>${esc(g.t)}</h3><small>${g.n.length} scripts · Price on request</small></div><button type="button" class="sgb" data-pack="${g.id}"><svg aria-hidden="true"><use href="#ic-bag"/></svg>Buy the ${g.k} pack</button></div><div class="sgl">${g.n.map((x) => cardH(ALL.find((y) => y.c === x[0]))).join('')}</div></section>`,
    ).join('') + '<p class="sempty" id="sempty" hidden>No scripts match your search.</p>';
  (document.getElementById('stcount') || {}).textContent = ALL.length;
  const store = document.getElementById('store');
  let stFocus = null;
  const openStore = (e) => {
    stFocus = e?.currentTarget || null;
    store.hidden = false;
    document.body.classList.add('stopen');
    store.querySelector('.pmx').focus({ preventScroll: true });
  };
  const closeStore = () => {
    store.hidden = true;
    document.body.classList.remove('stopen');
    stFocus?.focus({ preventScroll: true });
  };
  document.querySelectorAll('[data-store]').forEach((b) => b.addEventListener('click', openStore));
  store.querySelectorAll('[data-stclose]').forEach((b) => b.addEventListener('click', closeStore));
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !store.hidden) closeStore();
  });
  let sfv = 'all';
  const sq = document.getElementById('sq');
  const applyS = () => {
    const q = sq.value.trim().toLowerCase();
    let any = 0;
    stg.querySelectorAll('.sgp').forEach((sec) => {
      let n = 0;
      sec.querySelectorAll('.sc').forEach((c) => {
        const ok = (sfv === 'all' || c.dataset.g === sfv) && (!q || c.dataset.q.includes(q));
        c.hidden = !ok;
        n += ok;
      });
      sec.hidden = !n;
      any += n;
    });
    document.getElementById('sempty').hidden = !!any;
  };
  const sfb = [...store.querySelectorAll('.stf button')];
  sfb.forEach((b) =>
    b.addEventListener('click', () => {
      sfv = b.dataset.sf;
      sfb.forEach((x) => x.setAttribute('aria-pressed', x === b));
      applyS();
      store.querySelector('.stp').scrollTo({ top: 0 });
    }),
  );
  sq.addEventListener('input', applyS);
  const toForm = (where, msg) => {
    closeStore();
    const ty = document.getElementById('ty');
    [...ty.options].forEach((o) => {
      if (o.text.startsWith('BIM automation')) ty.value = o.value;
    });
    document.getElementById('st').value = where;
    document.getElementById('ms').value = msg;
    if (window.matchMedia('(max-width:640px)').matches && window.__openEnquiry) {
      window.__openEnquiry();
      return;
    }
    document.getElementById('contact').scrollIntoView({ behavior: calm3 ? 'auto' : 'smooth' });
    setTimeout(() => document.getElementById('nm').focus({ preventScroll: true }), 600);
  };
  document.getElementById('iandi-pro-enquire')?.addEventListener('click', () => {
    toForm(
      'I&I BIM Tools Pro licence',
      'I would like information about the I&I BIM Tools Pro licence, supported Revit versions, price, activation and installation. Please contact me with the official purchase process.',
    );
  });
  stg.querySelectorAll('[data-buy]').forEach((b) =>
    b.addEventListener('click', () => {
      const x = ALL.find((y) => y.c === b.dataset.buy);
      toForm(
        'Script store',
        `I would like to buy script ${x.c}: ${x.t} (${x.f}). Please send the price, licence details and setup steps. We use Revit ____.`,
      );
    }),
  );
  stg.querySelectorAll('[data-pack]').forEach((b) =>
    b.addEventListener('click', () => {
      const g = SG.find((y) => y.id === b.dataset.pack);
      toForm(
        'Script store',
        `I would like to buy the ${g.k} pack: ${g.t} (${g.n.length} scripts: ${g.n.map((x) => x[0]).join(', ')}). Please send the price, licence details and setup steps. We use Revit ____.`,
      );
    }),
  );

  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if ('IntersectionObserver' in window && !reduce) {
    const els = document.querySelectorAll(
      '.head, .art, .wt, .disc, .auto, .code, .step, .qa, .person, .lv, .pgal figure, .alsog div, .why, .intro > *',
    );
    els.forEach((e) => e.classList.add('rv'));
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
      dp.textContent = 'We will get back to you soon. For anything urgent, call 952 600 4440.';
      ['nm', 'ph', 'co', 'st', 'ms'].forEach((id) => (document.getElementById(id).value = ''));
    } else {
      dh.textContent = 'Your enquiry could not be sent';
      dp.textContent = 'Please copy it and email it to info@i-and-i-bim.com, or call to talk it through.';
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
