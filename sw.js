// Unofficial DLIMS fee estimator service worker.
// Cache name is scoped/versioned; activation deletes ONLY this app's old
// caches (never other projects on the same origin). /api/ is never cached.
// Fee JSON and page: network-first with cache fallback (fresh rates online,
// honest offline fallback; the page shows the rates-verified date).
const CACHE_NAME = 'dlims-calc-v12-formb-onepage-2026-12-30';
const CACHE_PREFIX = 'dlims-calc-';
const CORE = ['./', './index.html', './dlims_fee_data.json'];
const OPTIONAL = ['./manifest.json', './icon.svg'];

self.addEventListener('install', (e) => {
  e.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    await cache.addAll(CORE);
    await Promise.allSettled(OPTIONAL.map((u) => cache.add(u)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (e) => {
  e.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter((k) => k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME)
      .map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.includes('/api/')) return; // never cache API quotes
  e.respondWith((async () => {
    try {
      const res = await Promise.race([
        fetch(e.request),
        new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), 3500)),
      ]);
      if (res && res.status === 200) {
        const copy = res.clone();
        caches.open(CACHE_NAME).then((c) => c.put(e.request, copy));
      }
      return res;
    } catch (err) {
      const cached = await caches.match(e.request, { ignoreSearch: e.request.mode === 'navigate' });
      if (cached) return cached;
      if (e.request.mode === 'navigate') {
        const shell = await caches.match('./index.html');
        if (shell) return shell;
      }
      throw err;
    }
  })());
});
