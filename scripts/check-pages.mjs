// Checks the built website (out/) for its real pages: docs/superpowers/plans/2026-12-21-website-pages.md.
// Build first, then run `node scripts/check-pages.mjs pages tools nav icons team speed`.
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { CATALOG } from '../store/lib/server/catalog.js';
import { PROJECTS } from '../lib/home/projects-data.js';

// The Tools page's price list (lib/home/tool-prices.js), also tried with price lists the store may have later.
const { toolPrices } = await import('../lib/home/tool-prices.js').catch(() => ({}));

// Section links made for the home page (#contact, #services…) are sent to the page that has the section.
const { PAGE_OF = {} } = await import('../lib/home/page-links.js').catch(() => ({}));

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
const strip = (html) => html.replace(/<!-- -->/g, '');
const css = () =>
  existsSync('out/_next/static')
    ? readdirSync('out/_next/static', { recursive: true })
        .filter((name) => name.endsWith('.css'))
        .map((name) => readFileSync(join('out/_next/static', name), 'utf8'))
        .join('\n')
    : '';
const tiles = (html) => (html.split('id="c3t"')[1] || '').split('class="c3nav"')[0];
const safely = (test) => {
  try {
    return test();
  } catch {
    return false;
  }
};

const checks = {
  pages: () => {
    const all = ['/', ...PAGES].map(read);
    const titles = all.map(title);
    const descriptions = all.map(description);
    const links = ['/', ...PAGES].map((path) => {
      const html = read(path);
      const dead = [...html.matchAll(/href="#([^"]+)"/g)]
        .map(([, id]) => id)
        .filter((id) => !html.includes(`id="${id}"`) && !read(PAGE_OF[id] || '/none').includes(`id="${id}"`));
      return [
        `${path}: every # link leads to its section${dead.length ? ` (not: ${[...new Set(dead)].join(', ')})` : ''}`,
        dead.length === 0,
      ];
    });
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
    }).concat(links, [
      [
        'the project tiles are in the page itself (/ and /projects)',
        ['/', '/projects'].every(
          (path) => (tiles(read(path)).match(/class="card3"/g) || []).length === PROJECTS.length,
        ),
      ],
      [
        'every page, the 404 page too, sends an http:// visit to https://',
        ['/', ...PAGES, '/404'].every((path) =>
          read(path).includes("location.replace('https:'+location.href.slice(5))"),
        ),
      ],
      [
        'the 404 page sends an address ending in / to the page without it',
        /location\.replace\(location\.pathname\.replace\(/.test(
          existsSync('out/404.html') ? readFileSync('out/404.html', 'utf8') : '',
        ),
      ],
    ]);
  },
  tools: () => {
    const html = read('/store');
    const min = (prefix) =>
      Math.min(
        ...Object.entries(CATALOG)
          .filter(([sku]) => sku.startsWith(prefix))
          .map(([, item]) => item.inr),
      );
    const prices = [min('TOOL'), min('PACK'), CATALOG.YEAR.inr, CATALOG.PRO.inr, CATALOG.PRO.regular?.inr]
      .filter(Boolean)
      .map(inr);
    return [
      [
        '/store: indexable, no forward',
        html !== '' && !/http-equiv="refresh"/.test(html) && !/noindex/.test(html),
      ],
      ...prices.map((price) => [`/store: shows ${price} from the store's price list`, html.includes(price)]),
      ['/store: download button', html.includes('href="https://store.i-and-i-bim.com/#download"')],
      ['/store: buy button', html.includes('href="https://store.i-and-i-bim.com/#licence"')],
      ['/store: ribbon picture', /<img[^>]*bim-tools-ribbon\.png/.test(html)],
      [
        '/store: the two Pro prices are apart, and the old one is read as "usually"',
        !(CATALOG.PRO.regular?.inr > CATALOG.PRO.inr) ||
          strip(html).includes(
            `${inr(CATALOG.PRO.inr)} <s><span class="sr">usually </span>${inr(CATALOG.PRO.regular.inr)}</s>`,
          ),
      ],
      [
        '/store: the price list copes when the launch offer ends',
        safely(() =>
          [undefined, { usd: 1999 }, { inr: CATALOG.PRO.inr }].every((regular) => {
            const pro = toolPrices({ ...CATALOG, PRO: { ...CATALOG.PRO, regular } }).find(
              (item) => item.name === 'All Access Pro',
            );
            return !pro.was && !JSON.stringify(pro).includes('NaN');
          }),
        ),
      ],
      [
        '/store: single-tool and pack prices link to them in the store',
        (html.match(/href="https:\/\/store\.i-and-i-bim\.com\/#packs"/g) || []).length === 2,
      ],
      [
        '/store: the ribbon picture scrolls with the keyboard too',
        /<div class="tl-frame"[^>]*tabindex="0"[^>]*role="region"[^>]*aria-label="[^"]+"/.test(html),
      ],
      [
        "the store's price and tool lists say the website reads them, and import nothing",
        ['store/lib/server/catalog.js', 'store/lib/store/tools.js'].every((path) => {
          const source = readFileSync(path, 'utf8');
          return source.includes('Also read by the website build') && !/^\s*import\s/m.test(source);
        }),
      ],
      [
        'the publish workflow runs these page checks',
        readFileSync('.github/workflows/pages-store.yml', 'utf8').includes(
          'node scripts/check-pages.mjs pages tools nav team',
        ),
      ],
      [
        "the website rebuilds when the store's prices or tools change",
        ['store/lib/server/catalog.js', 'store/lib/store/tools.js'].every((path) =>
          readFileSync('.github/workflows/pages-store.yml', 'utf8').includes(`- ${path}`),
        ),
      ],
    ];
  },
  nav: () => {
    const sitemap = existsSync('out/sitemap.xml') ? readFileSync('out/sitemap.xml', 'utf8') : '';
    return [
      [
        'the current menu page is underlined, not only gold',
        /aria-current=["']?page["']?\]\{[^}]*text-decoration[^}]*underline/.test(css()),
      ],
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
          [`${path}: footer links to About`, footer(html).includes('href="/about"')],
        ];
      }),
    ];
  },
  // The owner's requests: the Leadership cards show each role, without photos or names; clicking a card opens a
  // pop-up with that person's photo and name (lib/home/team-profiles.js reads them from the card's data).
  team: () => [
    ...['/', '/about'].flatMap((path) => {
      const team = (read(path).match(/<section[^>]*id="team"[\s\S]*?<\/section>/) || [''])[0];
      return [
        [`${path}: Leadership section built`, team !== ''],
        [`${path}: the cards show no photos`, !/<img/.test(team)],
        [
          `${path}: the cards show no names`,
          !/Wilson|Irfana/.test(team.replace(/ data-[a-z]+="[^"]*"/g, '')),
        ],
        [
          `${path}: each card carries the photo and name its pop-up shows`,
          team.includes('data-name="Wilson Louis" data-photo="/media/wilson-louis-founder-and-bim.webp"') &&
            team.includes(
              'data-name="Irfana Asharaf" data-photo="/media/irfana-asharaf-managing-partner.webp"',
            ),
        ],
        [
          `${path}: both roles kept`,
          team.includes('class="role">Founder and BIM Manager</p>') &&
            team.includes('class="role">Managing Partner · BIM Engineer · Civil Engineer</p>'),
        ],
        [
          `${path}: both descriptions kept`,
          team.includes('15+ years of experience in BIM management') &&
            team.includes('A civil engineer and BIM engineer'),
        ],
      ];
    }),
    [
      "the leaders' photos are published for the pop-up",
      existsSync('out/media/wilson-louis-founder-and-bim.webp') &&
        existsSync('out/media/irfana-asharaf-managing-partner.webp'),
    ],
  ],
  // The logo beside the site name in search results: a square icon whose side is a multiple of 48 px, and a
  // square logo for the business in the search data. Checks the website build and the store build.
  icons: () => {
    const home = read('/');
    const store = existsSync('store/.next/server/app/index.html')
      ? readFileSync('store/.next/server/app/index.html', 'utf8')
      : '';
    const json = (home.match(/<script type="application\/ld\+json">([^<]*)<\/script>/) || [])[1] || '{}';
    const graph = JSON.parse(json)['@graph'] || [];
    const business = graph.find((item) => item['@type'] === 'ProfessionalService') || {};
    const square48 = /<link rel="icon" href="\/icon\.png[^"]*"[^>]*sizes="(\d+)x\1"/;
    const size = (html) => +((html.match(square48) || [])[1] || 0);
    return [
      [
        'website: favicon.ico',
        home.includes('<link rel="icon" href="/favicon.ico') && existsSync('out/favicon.ico'),
      ],
      ['website: square icon, a multiple of 48 px', size(home) > 0 && size(home) % 48 === 0],
      ['website: apple touch icon', /<link rel="apple-touch-icon" href="\/apple-icon\.png/.test(home)],
      [
        'website: business logo in the search data',
        business.logo === `${SITE}/media/logo-square.png` && existsSync('out/media/logo-square.png'),
      ],
      ['store: square icon, a multiple of 48 px', size(store) > 0 && size(store) % 48 === 0],
      ['store: no wide logo as its icon', !/rel="icon" href="\/img\/logo\.png"/.test(store)],
    ];
  },
  // Phones on mobile data: what a page needs before it shows, and what it keeps for the next visit.
  speed: () => {
    const all = ['/', ...PAGES].map(read);
    const home = read('/');
    const styles = css();
    const kb = (path) =>
      existsSync('out' + path) ? Math.round(statSync('out' + path).size / 1024) : Infinity;
    const small = [...tiles(home).matchAll(/<img[^>]*src="([^"]+)"/g)].map(([, src]) => src);
    const eager = [...home.matchAll(/<img[^>]*>/g)]
      .map(([tag]) => tag)
      .filter((tag) => !tag.includes('loading="lazy"'))
      .map((tag) => (tag.match(/ src="([^"]+)"/) || [])[1])
      .filter(Boolean);
    const backgrounds = [...styles.matchAll(/url\((\/media\/[^)]+)\)/g)].map(([, src]) => src);
    const first = [...new Set([...small, ...eager, ...backgrounds])];
    const total = first.reduce((sum, src) => sum + kb(src), 0);
    const worker = existsSync('out/sw.js') ? readFileSync('out/sw.js', 'utf8') : '';
    return [
      [
        'no page waits for Google Fonts',
        all.every((html) => html && !/fonts\.(googleapis|gstatic)\.com/.test(html)),
      ],
      [
        'the fonts are on the site itself, and the first two are asked for early',
        ['inter-latin', 'space-grotesk-latin'].every(
          (name) =>
            kb(`/fonts/${name}.woff2`) < 60 && all.every((html) => html.includes(`/fonts/${name}.woff2`)),
        ),
      ],
      [
        `all ${PROJECTS.length} project tiles use small pictures`,
        small.length === PROJECTS.length && small.every((src) => kb(src) <= 60),
      ],
      [`the home page's first pictures are light (${total} KB, limit 700)`, total <= 700],
      [
        `no single one is heavy (${first.filter((src) => kb(src) > 130).join(', ') || 'none'})`,
        first.every((src) => kb(src) <= 130),
      ],
      [
        'repeat visits come from the browser: the worker keeps pages, fonts and pictures',
        ['_next/static', '/fonts/', '/media/', 'navigate'].every((x) => worker.includes(x)),
      ],
      [
        'the worker leaves other sites, forms and video alone',
        /method !== 'GET'/.test(worker) && /origin/.test(worker) && /range/.test(worker),
      ],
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
