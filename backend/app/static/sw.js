self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open("projectbtc-v2").then((cache) =>
      cache.addAll(["/", "/static/styles.css", "/static/app.js", "/manifest.json"]),
    ),
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== "projectbtc-v2").map((key) => caches.delete(key)))),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  event.respondWith(
    fetch(event.request).catch(() => caches.match(event.request).then((response) => response || caches.match("/"))),
  );
});
