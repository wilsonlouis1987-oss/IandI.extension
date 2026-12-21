// Checks that the built website (out/) and store (store/.next/) carry the store look:
// docs/superpowers/plans/2026-12-18-store-fonts-everywhere.md. Build both first, then run
// `node scripts/check-look.mjs 1 2 3 4 5 6 7` (one number per task of the plan; 7 is a follow-up).
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const read = (path) => readFileSync(path, 'utf8');
const cssIn = (dir) =>
  readdirSync(dir, { recursive: true })
    .filter((file) => file.endsWith('.css'))
    .map((file) => read(join(dir, file)))
    .join('\n');
const site = () => ({ html: read('out/index.html'), css: cssIn('out/_next/static') });
const storePage = (page) => read(`store/.next/server/app/${page}.html`);

const checks = {
  1: () => {
    const { html, css } = site();
    return [
      ['old fonts gone from the website', !/Cormorant|Cinzel|Jost|Pinyon/.test(html + css)],
      ['store fonts loaded', /family=Inter/.test(html) && /family=Space\+Grotesk/.test(html)],
      ['headings in Space Grotesk', /Space Grotesk/.test(css)],
    ];
  },
  2: () => {
    const { html, css } = site();
    const header = (html.match(/<header>[\s\S]*?<\/header>/) || [''])[0];
    return [
      ['logo in the website header', /class="brand"[\s\S]{0,300}?<img[^>]*logo-hero\.png/.test(header)],
      ['store header colours', /#3a2e14/i.test(css) && /#e8c877/i.test(css)],
    ];
  },
  3: () =>
    ['refund', 'privacy', 'terms'].flatMap((page) => {
      const html = storePage(page);
      return [
        [`${page}: full store header`, /hdr-nav/.test(html) && /hdr-logo/.test(html)],
        [`${page}: menu links reach the store home`, /href="\/#faq"/.test(html)],
      ];
    }),
  4: () => {
    // The checkout reads its address bar, so it is not built ahead: check its source.
    const jsx = read('store/components/buy/Checkout.jsx');
    const bar = (jsx.match(/<header className="co-bar">[\s\S]*?<\/header>/) || [''])[0];
    return [
      ['checkout bar shows the small logo', /logo-header\.png/.test(bar)],
      ['checkout bar shows the name', /for Autodesk Revit/.test(bar)],
    ];
  },
  5: () => {
    const html = storePage('index');
    const css = cssIn('store/.next/static');
    const stars = (html.match(/class="hdr-stars"[\s\S]*?<\/span>/) || [''])[0];
    // The reduced-motion block that mentions the shine.
    const still =
      (css.match(/@media \(prefers-reduced-motion: ?reduce\)\s*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}/g) || []).find(
        (block) => block.includes('hdr-shine'),
      ) || '';
    return [
      ['logo shine and six stars', /class="hdr-shine"/.test(html) && (stars.match(/<i/g) || []).length === 6],
      ['glow on the logo', /hdr-fx[^{}]*img[^{}]*\{[^}]*drop-shadow/.test(css)],
      [
        'still for reduced motion: no shine, stars stopped',
        /\.hdr-shine\s*\{\s*display:\s*none/.test(still) &&
          /\.hdr-stars i\s*\{\s*animation:\s*none/.test(still),
      ],
      [
        'header logo is a small file (under 60 KB)',
        /logo-header\.png/.test(html) &&
          existsSync('store/public/img/logo-header.png') &&
          statSync('store/public/img/logo-header.png').size < 60000,
      ],
    ];
  },
  // The forwarding page and the admin page use the font stacks without Google's stylesheet:
  // the forward must not wait on it, and the admin page takes no third-party CSS.
  6: () => {
    const forward = read('out/store.html');
    return [
      ['website /store page uses the store fonts', /Inter, system-ui, sans-serif/.test(forward)],
      ['website /store page does not wait on Google', !/fonts\.googleapis\.com\/css2/.test(forward)],
      ['store admin page fonts', /Space Grotesk/.test(read('store/app/admin/admin.css'))],
      ['store admin page takes no third-party CSS', !/fonts\.googleapis\.com\/css2/.test(storePage('admin'))],
    ];
  },
  // The owner's follow-up: the website's header logo moves like the store's (glow, shine, six stars).
  7: () => {
    const { html, css } = site();
    const header = (html.match(/<header>[\s\S]*?<\/header>/) || [''])[0];
    const stars = (header.match(/class="hdr-stars"[\s\S]*?<\/span>/) || [''])[0];
    const still =
      (css.match(/@media \(prefers-reduced-motion: ?reduce\)\s*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}/g) || []).find(
        (block) => block.includes('hdr-shine'),
      ) || '';
    return [
      [
        'website header logo: shine and six stars',
        /class="hdr-shine"/.test(header) && (stars.match(/<i/g) || []).length === 6,
      ],
      ['website header logo: glow', /hdr-fx[^{}]*img[^{}]*\{[^}]*drop-shadow/.test(css)],
      [
        'website header logo: still for reduced motion',
        /\.hdr-shine\s*\{\s*display:\s*none/.test(still) &&
          /\.hdr-stars i\s*\{\s*animation:\s*none/.test(still),
      ],
    ];
  },
};

let failed = 0;
for (const task of process.argv.slice(2)) {
  for (const [name, ok] of checks[task]()) {
    console.log(`${ok ? 'ok  ' : 'FAIL'} task ${task}: ${name}`);
    if (!ok) failed++;
  }
}
console.log(failed ? `${failed} check(s) failed` : 'all checks passed');
process.exit(failed ? 1 : 0);
