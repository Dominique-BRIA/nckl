/* NCKL — service worker : le site reste consultable sans réseau.
 * Stratégie « cache d'abord » : une fois la visite faite, plus rien n'est
 * demandé au réseau. Le cache porte le numéro du paquet, donc une nouvelle
 * version du corpus remplace proprement l'ancienne.
 */
/* global self, caches, fetch */
var CACHE = "nckl-" + (self.NCKL_PACK_VERSION || "0");
var CORE = self.NCKL_CORE_FILES || ["./"];

self.addEventListener("install", function (ev) {
  ev.waitUntil(
    caches.open(CACHE).then(function (c) {
      return c.addAll(CORE).catch(function () { /* une absence ne bloque pas l'installation */ });
    }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (ev) {
  ev.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        return k === CACHE ? null : caches.delete(k);
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (ev) {
  if (ev.request.method !== "GET") return;
  ev.respondWith(
    caches.match(ev.request).then(function (hit) {
      if (hit) return hit;
      return fetch(ev.request).then(function (res) {
        if (res && res.status === 200 && res.type === "basic") {
          var copy = res.clone();
          caches.open(CACHE).then(function (c) { c.put(ev.request, copy); });
        }
        return res;
      }).catch(function () {
        return caches.match("./index.html");
      });
    })
  );
});
