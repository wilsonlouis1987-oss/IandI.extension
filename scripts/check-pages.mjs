// Checks the built website (out/) for its real pages: docs/superpowers/plans/2026-12-21-website-pages.md.
// Build first, then run `node scripts/check-pages.mjs pages tools nav`.
import { existsSync, readFileSync } from 'node:fs';
import { CATALOG } from '../store/lib/server/catalog.js';

const SITE = 'https://i-and-i-bim.com';
const PAGES = ['/about', '/services', '/projects', '/bim-automation', '/contact', '/store'];
const MENU = ['/services', '/projects', '/bim-automation', '/store', '/about'];

const file = (path) => `out${path === '/' ? '/index' : path}.html`;
const read = (path) => (existsSync(file(path)) ? readFileSync(file(path), 'utf8') : '');
const title = (html) => (html.match(/<title>([^<]*)<\/title>/) || [])[1];
const description = (html) => (html.match(/<meta name="description" content="([^"]*)"/) || [])[1];
const canonical = (html) => (html.match(/<link rel="canonical" href="([^"]*)"/) || [])[1];
const header = (html) => (html.match(/<header>[\s\S]*?<\/header>/) || [''])[0];
const footer = (html) => (html.match(/<footer[\s\S]*?<\/footer>/) || [''])[0];
const inr = (paise) => '₹' + (paise / 100).toLocaleString('en-IN');

const checks = {
  pages: () => {
    const all = ['/', ...PAGES].map(read);
    const titles = all.map(title);
    const descriptions = all.map(description);
    return PAGES.flatMap((path) => {
      const html = read(path);
      return [
        [`${path}: built`, html !== ''],
        [
          `${path}: its own title`,
          / \| I&amp;I BIM Engineering Consultant$/.test(title(html) || '') &&
            titles.filter((t) => t === title(html)).length === 1,
        ],
        [
          `${path}: its own description`,
          !!description(html) && descriptions.filter((d) => d === description(html)).length === 1,
        ],
        [`${path}: canonical address`, canonical(html) === SITE + path],
        [`${path}: one h1`, (html.match(/<h1[\s>]/g) || []).length === 1],
      ];
    });
  },
  tools: () => {
    const html = read('/store');
    const min = (prefix) =>
      Math.min(
        ...Object.entries(CATALOG)
          .filter(([sku]) => sku.startsWith(prefix))
          .map(([, item]) => item.inr),
      );
    const prices = [min('TOOL'), min('PACK'), CATALOG.YEAR.inr, CATALOG.PRO.inr, CATALOG.PRO.regular.inr].map(
      inr,
    );
    return [
      [
        '/store: indexable, no forward',
        html !== '' && !/http-equiv="refresh"/.test(html) && !/noindex/.test(html),
      ],
      ...prices.map((price) => [`/store: shows ${price} from the store's price list`, html.includes(price)]),
      ['/store: download button', html.includes('href="https://store.i-and-i-bim.com/#download"')],
      ['/store: buy button', html.includes('href="https://store.i-and-i-bim.com/#licence"')],
      ['/store: ribbon picture', /<img[^>]*bim-tools-ribbon\.png/.test(html)],
    ];
  },
  nav: () => {
    const sitemap = existsSync('out/sitemap.xml') ? readFileSync('out/sitemap.xml', 'utf8') : '';
    return [
      [
        'sitemap lists the seven addresses',
        ['/', ...PAGES].every((path) => sitemap.includes(`<loc>${SITE}${path}</loc>`)),
      ],
      ...['/', ...PAGES].flatMap((path) => {
        const html = read(path);
        const head = header(html);
        return [
          [
            `${path}: menu links to the pages`,
            MENU.every((link) => head.includes(`href="${link}"`)) && head.includes('href="/contact"'),
          ],
          [
            `${path}: current page marked`,
            path === '/' || new RegExp(`href="${path}"[^>]*aria-current="page"`).test(head),
          ],
          [`${path}: footer links to pages, not to # sections`, !/href="#/.test(footer(html))],
        ];
      }),
    ];
  },
};

let failed = 0;
for (const group of process.argv.slice(2)) {
  for (const [name, ok] of checks[group]()) {
    console.log(`${ok ? 'ok  ' : 'FAIL'} ${group}: ${name}`);
    if (!ok) failed++;
  }
}
console.log(failed ? `${failed} check(s) failed` : 'all checks passed');
process.exit(failed ? 1 : 0);
