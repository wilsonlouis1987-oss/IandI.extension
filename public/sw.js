// Browser caching for i-and-i-bim.com (registered by components/home/HomeScripts.jsx). GitHub Pages sends every file
// with "keep for 10 minutes" and has no setting for it, so this worker keeps the site's own files instead.
//   pages            the newest from the internet; the kept copy when the connection is slow (4 s) or gone
//   scripts, fonts   the kept copy: their names change when their content does
//   pictures         the kept copy at once, and a check for a newer one behind it (usually a tiny "not changed")
// To throw every kept file away for all visitors, change VERSION.
const VERSION = 'site-1';
const LIMIT = 90; // files kept per kind; the oldest go first

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) =>
  event.waitUntil(
    caches
      .keys()
      .then((names) => Promise.all(names.filter((n) => !n.startsWith(VERSION)).map((n) => caches.delete(n))))
      .then(() => self.clients.claim()),
  ),
);

const kind = (path) =>
  path.startsWith('/_next/static/') || path.startsWith('/fonts/')
    ? 'static'
    : path.startsWith('/media/')
      ? 'media'
      : '';

async function keep(name, request, response) {
  if (!response || !response.ok || response.type !== 'basic') return;
  const cache = await caches.open(`${VERSION}-${name}`);
  await cache.put(request, response);
  const keys = await cache.keys();
  await Promise.all(keys.slice(0, Math.max(0, keys.length - LIMIT)).map((key) => cache.delete(key)));
}
const kept = (name, request) => caches.open(`${VERSION}-${name}`).then((cache) => cache.match(request));

self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  // Forms, other sites (the store, its server) and video in pieces go straight to the internet.
  if (request.method !== 'GET' || url.origin !== self.location.origin || request.headers.has('range')) return;

  const fetched = (name, key = request) =>
    fetch(request).then((response) => {
      event.waitUntil(keep(name, key, response.clone()).catch(() => {}));
      return response;
    });

  if (request.mode === 'navigate') {
    const key = url.origin + url.pathname; // one copy per page, whatever follows the "?"
    const fresh = fetched('pages', key);
    event.waitUntil(fresh.catch(() => {}));
    event.respondWith(
      kept('pages', key).then((copy) => {
        if (!copy) return fresh;
        const slow = new Promise((resolve) => setTimeout(resolve, 4000, copy));
        return Promise.race([fresh, slow]).catch(() => copy);
      }),
    );
    return;
  }
  const name = kind(url.pathname);
  if (name === 'static') event.respondWith(kept(name, request).then((copy) => copy || fetched(name)));
  if (name === 'media') {
    event.respondWith(
      kept(name, request).then((copy) => {
        if (!copy) return fetched(name);
        event.waitUntil(fetched(name).catch(() => {}));
        return copy;
      }),
    );
  }
});

// The first visit loads before this worker runs. The page then sends what it loaded; the browser still has those
// files, so keeping them here downloads nothing again.
self.addEventListener('message', (event) => {
  if (!Array.isArray(event.data)) return;
  const own = [...new Set(event.data)]
    .map((address) => new URL(address, self.location.origin))
    .filter((url) => url.origin === self.location.origin);
  event.waitUntil(
    Promise.all(
      own.map(async (url) => {
        const name = kind(url.pathname) || (url.pathname.includes('.') ? '' : 'pages');
        const key = url.origin + url.pathname;
        if (!name || (await kept(name, key))) return;
        await keep(name, key, await fetch(key, { cache: 'force-cache' }));
      }),
    ).catch(() => {}),
  );
});
