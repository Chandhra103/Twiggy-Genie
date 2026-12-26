/* Twiggy Genie service worker: cache-first for static GETs, network-first
   for navigations; API/chat requests are never cached. */
const CACHE = "twiggy-genie-v1";

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return;

  event.respondWith(
    (async () => {
      const cached = await caches.match(request);
      try {
        const fresh = await fetch(request);
        if (fresh.ok) {
          const copy = fresh.clone();
          const cache = await caches.open(CACHE);
          cache.put(request, copy);
        }
        return fresh;
      } catch {
        return cached || caches.match("/");
      }
    })()
  );
});
