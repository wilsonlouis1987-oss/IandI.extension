// Makes the 96 x 96 icon.png of every button and menu of the I&I BIM Tools tab, in the style of the store's ribbon
// picture: a pastel circle (colour family by panel), a Tabler glyph in two tones (soft filled shape under a deep
// outline), and for the "More ..." menus a dark I&I badge. map.json says which Tabler icon each button gets
// ("menu:" prefix for a pulldown menu; the More menus ignore their glyph but still need a key).
//
//   cd revit/icon-maker && npm install && npm run icons            rewrite every icon.png in the tab
//   node make-icons.js --sheet review.png                            also draw all of them at Revit's sizes
//
// After adding or renaming a button: add it to map.json (pick a name from https://tabler.io/icons), run this,
// and commit the new icon.png. A button missing from map.json is listed and keeps its old icon.
const fs = require('fs');
const path = require('path');
const { Resvg } = require('@resvg/resvg-js');

const TAB = path.join(__dirname, '..', 'IandI.extension', 'I&I BIM Tools.tab');
const ICONS = path.join(__dirname, 'node_modules', '@tabler', 'icons', 'icons');
const map = JSON.parse(fs.readFileSync(path.join(__dirname, 'map.json'), 'utf8'));

const STROKE = 2.1; // Tabler draws at 2 on a 24 grid; a touch heavier stays clear at Revit's 16 px
const GOLD = '#E8C877'; // brand gold
const NAVY = '#1F2737'; // badge face
const BADGE_EDGE = '#C9A45C';

// Colour family by top-level panel: circle fill, ring, deep outline, accent fill.
const FAMILY = {
  Setup: ['#FDEFD3', '#E7B25A', '#A85A0A', '#F6B73C'],
  Model: ['#DCE8FB', '#7FA6E6', '#1E4FB8', '#6EA8FE'],
  Annotate: ['#ECE4FB', '#A88BE0', '#5B2BB5', '#B99AF5'],
  Interior: ['#DDF3E4', '#7CC596', '#17703A', '#6DD493'],
  Issue: ['#FCE1E4', '#E68A97', '#B4233A', '#FF8FA0'],
  'I&I': ['#F5EBCF', '#D4B26A', '#7A5A14', '#E8C877'],
};
FAMILY.Sheets = FAMILY.Annotate;

// Every pushbutton and pulldown folder of the tab.
function buttons(dir, out = [], panel = '') {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (!e.isDirectory()) continue;
    const p = path.join(dir, e.name);
    const m = /^(.*)\.(pushbutton|pulldown)$/.exec(e.name);
    if (m) out.push({ dir: p, panel, key: (m[2] === 'pulldown' ? 'menu:' : '') + m[1] });
    buttons(p, out, /^(.*)\.panel$/.exec(e.name)?.[1] || panel);
  }
  return out;
}

// The shapes of a Tabler icon, without its <svg> wrapper and its invisible 24 x 24 frame; null if there is none.
function glyph(kind, name) {
  const file = path.join(ICONS, kind, name + '.svg');
  if (!fs.existsSync(file)) return null;
  return fs
    .readFileSync(file, 'utf8')
    .replace(/^[\s\S]*?<svg[^>]*>/, '')
    .replace(/<\/svg>\s*$/, '')
    .replace(/<path stroke="none" d="M0 0h24v24H0z" fill="none"\s*\/>/, '');
}

// Pastel circle with the glyph 60 px wide in the middle (Tabler's 24 grid x 2.5): filled variant softly in the
// accent, outline variant on top in the deep colour. 96 px circle, ring 3 px (1.5 px at 32 px).
function icon(key, outline, filled, [fill, ring, deep, accent]) {
  const head = '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">';
  if (key.startsWith('menu:More ')) {
    return (
      head +
      `<rect x="3" y="3" width="90" height="90" rx="18" fill="${NAVY}" stroke="${BADGE_EDGE}" stroke-width="3"/>` +
      `<text x="48" y="52" text-anchor="middle" font-family="Segoe UI, Arial" font-weight="bold" font-size="30" fill="${GOLD}">I&amp;I</text>` +
      `<rect x="31" y="66" width="34" height="6" rx="3" fill="${accent}"/></svg>`
    );
  }
  const g = 'transform="translate(18 18) scale(2.5)"';
  return (
    head +
    `<circle cx="48" cy="48" r="44" fill="${fill}" stroke="${ring}" stroke-width="3"/>` +
    (filled ? `<g ${g} fill="${accent}" fill-opacity="0.55" stroke="none">${filled}</g>` : '') +
    `<g ${g} fill="none" stroke="${deep}" stroke-width="${STROKE}" stroke-linecap="round" stroke-linejoin="round">${outline}</g></svg>`
  );
}

const all = buttons(TAB);
const made = [];
const problems = [];
for (const b of all) {
  const name = map[b.key];
  const shapes = name && glyph('outline', name);
  const fam = FAMILY[b.panel];
  if (!shapes || !fam) {
    problems.push(!fam ? `${b.key}: no colour family for panel "${b.panel}"` : name ? `${b.key}: "${name}" is not a Tabler icon` : `${b.key}: not in map.json`);
    continue;
  }
  const svg = icon(b.key, shapes, glyph('filled', name), fam);
  fs.writeFileSync(path.join(b.dir, 'icon.png'), new Resvg(svg).render().asPng());
  made.push({ key: b.key, svg });
}
console.log(`${made.length} of ${all.length} icons made`);
if (problems.length) console.log('kept the old icon:\n  ' + problems.join('\n  '));

// The watermark behind the Annotate group (lib/iilic_watermark.png, set by lib/iilic_ribbon.py): "I&I" in brand gold
// at 16 % on a transparent 2 : 1 canvas, letters in the top three quarters.
const WM = path.join(__dirname, '..', 'IandI.extension', 'lib', 'iilic_watermark.png');
const wmSvg = (bg) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="360" height="180" viewBox="0 0 360 180">${bg || ''}` +
  `<text x="180" y="125" text-anchor="middle" font-family="Arial Black, Arial, Segoe UI, sans-serif" font-weight="900" font-size="132" fill="${GOLD}" fill-opacity="0.16">I&amp;I</text></svg>`;
const wmFonts = { font: { loadSystemFonts: true } };
fs.writeFileSync(WM, new Resvg(wmSvg(), wmFonts).render().asPng());
console.log('watermark: ' + WM);

// Optional review sheet: each icon at 32 px (large ribbon button) and 16 px (menu list), on Revit's light (#EEEEEE)
// and dark (#3B4453) ribbon colours, with its name.
const i = process.argv.indexOf('--sheet');
if (i > 0 && process.argv[i + 1]) {
  const cols = 6, cw = 300, ch = 46;
  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  let body = '';
  made.forEach((m, n) => {
    const x = (n % cols) * cw, y = Math.floor(n / cols) * ch;
    const inner = m.svg.replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '');
    const at = (dx, size, dy) =>
      `<svg x="${x + dx}" y="${y + dy}" width="${size}" height="${size}" viewBox="0 0 96 96">${inner}</svg>`;
    body +=
      `<rect x="${x}" y="${y}" width="76" height="${ch}" fill="#EEEEEE"/>` +
      `<rect x="${x + 76}" y="${y}" width="76" height="${ch}" fill="#3B4453"/>` +
      at(6, 32, 7) + at(48, 16, 15) + at(82, 32, 7) + at(124, 16, 15) +
      `<text x="${x + 158}" y="${y + 27}" font-family="Segoe UI, Arial" font-size="12">${esc(m.key.slice(0, 30))}</text>`;
  });
  // the watermark on Revit's light and dark ribbon colours, below the icons
  const wmInner = wmSvg().replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '');
  const wy = Math.ceil(made.length / cols) * ch;
  body +=
    `<rect x="0" y="${wy}" width="360" height="180" fill="#EEEEEE"/><rect x="360" y="${wy}" width="360" height="180" fill="#3B4453"/>` +
    `<svg x="0" y="${wy}" width="360" height="180" viewBox="0 0 360 180">${wmInner}</svg>` +
    `<svg x="360" y="${wy}" width="360" height="180" viewBox="0 0 360 180">${wmInner}</svg>`;
  const w = cols * cw, h = Math.ceil(made.length / cols) * ch + 180;
  const sheet = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><rect width="100%" height="100%" fill="#fff"/>${body}</svg>`;
  fs.writeFileSync(process.argv[i + 1], new Resvg(sheet, { font: { loadSystemFonts: true } }).render().asPng());
  console.log('review sheet: ' + process.argv[i + 1]);
}
