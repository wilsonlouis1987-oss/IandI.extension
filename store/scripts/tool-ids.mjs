// Builds lib/server/tool-ids.js: for each tool in lib/store/tools.js, the ID that its script in the Revit
// extension checks (the first argument of its guard(), require() or dyn_guard() call, also under another
// name such as _iandi_require()), or null when the script checks no licence (the tool is free).
// A single-tool licence must carry exactly that ID, or it unlocks nothing.
//
//   npm run tool-ids                 rewrite the file from ../revit (run after adding or renaming a tool)
//   npm run tool-ids -- <tab folder> read the extension from somewhere else
// The store tests compare the file with ../revit whenever that folder is there (as on GitHub Actions).
import { readdirSync, readFileSync, statSync, writeFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { TOOLS } from '../lib/store/tools.js';

const here = dirname(fileURLToPath(import.meta.url));
export const TAB = join(here, '..', '..', 'revit', 'IandI.extension', 'I&I BIM Tools.tab');
const OUT = join(here, '..', 'lib', 'server', 'tool-ids.js');

// Tools whose button in Revit has another name than the tool in the store's list.
const BUTTON = {
  'Architecture Standards': 'Architecture',
  'Interior Standards': 'Interior',
  'Structure Standards': 'Structure',
  'MEP Standards': 'MEP',
  'HVAC Standards': 'HVAC',
  'Electrical Standards': 'Electrical',
  'Plumbing Standards': 'Plumbing',
  'Fire Protection Standards': 'Fire Protection',
  'Import Standards From Excel': 'Import from Excel',
  'Export Standards To Excel': 'Export Standards',
  '3D Views and Elevations': '3D and Elevations',
  'Working Time Tracker': 'Tracker',
};

// Every tool script in the extension: its button name and the ID it checks (null: no licence check).
function scripts(tab) {
  const out = [];
  const walk = (d) =>
    readdirSync(d).forEach((f) => {
      const p = join(d, f);
      if (statSync(p).isDirectory()) return walk(p);
      if (!/^script\.(py|dyn)$/.test(f)) return;
      // dyn_guard(...), iilic_core.guard(...), _iandi_require(...): any name ending in guard or require
      const m = readFileSync(p, 'utf8').match(/(?:guard|require)\(\s*u?['"]([^'"]+)['"]/);
      out.push({
        button: p
          .split(/[\\/]/)
          .slice(-2, -1)[0]
          .replace(/\.\w+button$/, ''),
        id: m ? m[1] : null,
      });
    });
  walk(tab);
  return out;
}

// 'Model > More Model > B01 Grids from CAD' for every button: the names shown on the ribbon (the title in
// bundle.yaml, else the folder's name). Stacks only arrange buttons and have no name on the ribbon.
export function ribbonButtons(tab = TAB) {
  const out = new Set();
  const walk = (dir, path) =>
    readdirSync(dir, { withFileTypes: true }).forEach((f) => {
      const [, name, kind] = f.name.match(/^(.*)\.(panel|stack|pulldown|splitbutton|pushbutton)$/) || [];
      if (!f.isDirectory() || !kind) return;
      const sub = join(dir, f.name);
      const yaml = join(sub, 'bundle.yaml');
      const title = existsSync(yaml) && readFileSync(yaml, 'utf8').match(/^title:\s*"?([^"\r\n]+)"?/m);
      const here = kind === 'stack' ? path : [...path, title ? title[1].trim() : name];
      if (kind === 'pushbutton') out.add(here.join(' > '));
      else walk(sub, here);
    });
  walk(tab, []);
  return out;
}

// { tool name: ID } for every tool, plus the tools that could not be matched to a script.
export function readToolIds(tab = TAB) {
  const all = scripts(tab);
  const lc = (s) => String(s || '').toLowerCase();
  const ids = {};
  const missing = [];
  for (const t of TOOLS) {
    const sub = /^([A-F]\d\d)\.(\d\d)$/.exec(t.code); // A14.05 is the button "A14 05 ..."
    const s =
      all.find((x) => x.id === t.code) ||
      (sub && all.find((x) => x.button.startsWith(sub[1] + ' ' + sub[2] + ' '))) ||
      all.find((x) => lc(x.id) === lc(t.name)) ||
      all.find((x) => lc(x.button) === lc(BUTTON[t.name] || t.name)) ||
      all.find((x) => lc(x.button).startsWith(lc(t.code) + ' '));
    if (s) ids[t.name] = s.id;
    else missing.push(t.code + ' ' + t.name);
  }
  return { ids, missing };
}

export function render(ids) {
  return (
    '// Made by scripts/tool-ids.mjs from the Revit extension: do not edit by hand, run `npm run tool-ids`.\n' +
    '// Tool name in lib/store/tools.js -> the ID its script checks (null: the tool checks no licence).\n' +
    'export const TOOL_IDS = ' +
    JSON.stringify(ids, null, 2) +
    ';\n'
  );
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const tab = process.argv[2] || TAB;
  if (!existsSync(tab)) throw new Error('Revit extension not found at ' + tab);
  const { ids, missing } = readToolIds(tab);
  if (missing.length) throw new Error('No script found for: ' + missing.join(', '));
  writeFileSync(OUT, render(ids));
  const free = Object.keys(ids).filter((k) => ids[k] === null);
  console.log(
    `wrote ${Object.keys(ids).length} tools to lib/server/tool-ids.js; no licence check: ${free.join(', ')}`,
  );
}
