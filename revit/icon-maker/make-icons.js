// Makes the 96 x 96 icon.png of every button and menu of the I&I BIM Tools tab: a Tabler line icon in the brand
// gold on the brand's dark tile. map.json says which Tabler icon each button gets ("menu:" for a pulldown menu).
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
const TABLER = path.join(__dirname, 'node_modules', '@tabler', 'icons', 'icons', 'outline');
const map = JSON.parse(fs.readFileSync(path.join(__dirname, 'map.json'), 'utf8'));

const INK = '#0E1A2B'; // brand dark, as on the store and the website
const GOLD = '#E8C877'; // brand gold
const STROKE = 2.1; // Tabler draws at 2 on a 24 grid; a touch heavier stays clear at Revit's 16 px

// Every pushbutton and pulldown folder of the tab.
function buttons(dir, out = []) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (!e.isDirectory()) continue;
    const p = path.join(dir, e.name);
    const m = /^(.*)\.(pushbutton|pulldown)$/.exec(e.name);
    if (m) out.push({ dir: p, key: (m[2] === 'pulldown' ? 'menu:' : '') + m[1] });
    buttons(p, out);
  }
  return out;
}

// The shapes of a Tabler icon, without its <svg> wrapper and its invisible 24 x 24 frame.
function glyph(name) {
  const file = path.join(TABLER, name + '.svg');
  if (!fs.existsSync(file)) return null;
  return fs
    .readFileSync(file, 'utf8')
    .replace(/^[\s\S]*?<svg[^>]*>/, '')
    .replace(/<\/svg>\s*$/, '')
    .replace(/<path stroke="none" d="M0 0h24v24H0z" fill="none"\s*\/>/, '');
}

// Dark tile inset 3 px with rounded corners; the glyph 60 px wide in the middle (Tabler's 24 grid x 2.5).
function tile(shapes) {
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">' +
    `<rect x="3" y="3" width="90" height="90" rx="20" fill="${INK}"/>` +
    `<g transform="translate(18 18) scale(2.5)" fill="none" stroke="${GOLD}" stroke-width="${STROKE}" ` +
    `stroke-linecap="round" stroke-linejoin="round">${shapes}</g></svg>`
  );
}

const all = buttons(TAB);
const made = [];
const problems = [];
for (const b of all) {
  const name = map[b.key];
  const shapes = name && glyph(name);
  if (!shapes) {
    problems.push(name ? `${b.key}: "${name}" is not a Tabler icon` : `${b.key}: not in map.json`);
    continue;
  }
  const svg = tile(shapes);
  fs.writeFileSync(path.join(b.dir, 'icon.png'), new Resvg(svg).render().asPng());
  made.push({ key: b.key, svg });
}
console.log(`${made.length} of ${all.length} icons made`);
if (problems.length) console.log('kept the old icon:\n  ' + problems.join('\n  '));

// Optional review sheet: each icon at 32 px (large ribbon button) and 16 px (menu list), on Revit's light and
// dark ribbon colours, with its name.
const i = process.argv.indexOf('--sheet');
if (i > 0 && process.argv[i + 1]) {
  const cols = 6, cw = 300, ch = 46;
  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  let body = '';
  made.forEach((m, n) => {
    const x = (n % cols) * cw, y = Math.floor(n / cols) * ch;
    const inner = m.svg.replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '');
    body +=
      `<rect x="${x}" y="${y}" width="${cw / 2}" height="${ch}" fill="#EEEEEE"/>` +
      `<rect x="${x + 40}" y="${y}" width="24" height="${ch}" fill="#2F3540"/>` +
      `<svg x="${x + 4}" y="${y + 7}" width="32" height="32" viewBox="0 0 96 96">${inner}</svg>` +
      `<svg x="${x + 44}" y="${y + 15}" width="16" height="16" viewBox="0 0 96 96">${inner}</svg>` +
      `<text x="${x + 68}" y="${y + 27}" font-family="Segoe UI, Arial" font-size="12">${esc(m.key.slice(0, 34))}</text>`;
  });
  const w = cols * cw, h = Math.ceil(made.length / cols) * ch;
  const sheet = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><rect width="100%" height="100%" fill="#fff"/>${body}</svg>`;
  fs.writeFileSync(process.argv[i + 1], new Resvg(sheet, { font: { loadSystemFonts: true } }).render().asPng());
  console.log('review sheet: ' + process.argv[i + 1]);
}
