// Giữ khung app để mở được lúc mất mạng. Luôn ưu tiên bản mới trên mạng.
// Không giữ video hay dữ liệu ở đây; video cất riêng trong js/cat-may.js.
const HOM = 'khung-__BAN__';
const KHUNG = ['/', '/app.css', '/app.js', '/manifest.webmanifest', '/icon-180.png', '/icon-192.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(HOM).then(c => c.addAll(KHUNG.map(u => new Request(u, { cache: 'reload' })))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('khung-') && k !== HOM).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || !KHUNG.includes(u.pathname)) return;
  e.respondWith((async () => {
    const c = await caches.open(HOM);
    try {
      const r = await fetch(e.request, { signal: AbortSignal.timeout(5000) });
      if (r.ok) { await c.put(u.pathname, r.clone()); return r; }
      return (await c.match(u.pathname)) || r;
    } catch { return (await c.match(u.pathname)) || Response.error(); }
  })());
});
