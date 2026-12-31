const AD = "kamuradar-v1";
const KABUK = ["./", "index.html", "manifest.json", "icon.svg", "icon-180.png", "icon-192.png", "icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(AD).then(c => c.addAll(KABUK)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(adlar => Promise.all(adlar.filter(a => a !== AD).map(a => caches.delete(a))))
    .then(() => self.clients.claim()));
});
// Önce ağ, olmazsa son kopya. ?t= parametresi önbellek anahtarına girmez.
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  const anahtar = u.origin + u.pathname;
  e.respondWith(fetch(e.request).then(y => {
    if (y.ok) {
      const kopya = y.clone();
      e.waitUntil(caches.open(AD).then(c => c.put(anahtar, kopya)));
    }
    return y;
  }).catch(async () =>
    (await caches.match(anahtar)) ||
    (e.request.mode === "navigate" && await caches.match("index.html")) ||
    Response.error()));
});
