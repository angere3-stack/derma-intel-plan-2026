// 화면 파일을 아이폰에 저장해 연결이 끊겨도 열리게 하고, 알림을 받는다.
const KEEP = 'mellow-1', FILES = ['/', '/app.js', '/style.css', '/manifest.webmanifest', '/icon-180.png'];
self.addEventListener('install', e => e.waitUntil(caches.open(KEEP).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== KEEP).map(k => caches.delete(k)))).then(() => self.clients.claim())));

// 새 파일을 먼저 받고, 4초 안에 답이 없으면 저장해 둔 것을 쓴다. 자료(/api/)는 저장하지 않는다.
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/api/')) return;
  e.respondWith((async () => {
    const box = await caches.open(KEEP), old = await box.match(u.pathname);
    const fresh = fetch(e.request).then(r => { if (r.ok) box.put(u.pathname, r.clone()); return r; });
    if (!old) return fresh;
    fresh.catch(() => {});
    return Promise.race([fresh, new Promise(ok => setTimeout(() => ok(old), 4000))]).catch(() => old);
  })());
});

self.addEventListener('push', e => {
  const m = e.data ? e.data.json() : {};
  e.waitUntil(self.registration.showNotification(m.title || '멜로우 비교', { body: m.body || '', icon: '/icon-192.png', data: { tab: m.tab || '지금' } }));
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const to = '/#' + encodeURIComponent(e.notification.data.tab);
  e.waitUntil(clients.matchAll({ type: 'window', includeUncontrolled: true }).then(ws => ws.length ? ws[0].focus().then(w => w.postMessage({ tab: e.notification.data.tab })) : clients.openWindow(to)));
});
