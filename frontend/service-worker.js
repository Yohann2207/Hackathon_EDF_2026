// Le build fournit la liste des fichiers compilés. Le cache ne contient que l'interface.
/* global clients, REVISION, FICHIERS */
const PREFIXE = 'htb-interface-';
const NOM_CACHE = PREFIXE + REVISION;
const RESSOURCES = new Set(FICHIERS);

self.addEventListener('install', (evenement) => {
  evenement.waitUntil(
    (async () => {
      const cache = await caches.open(NOM_CACHE);
      await cache.addAll(FICHIERS.map((chemin) => new Request(chemin, { cache: 'reload' })));
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener('activate', (evenement) => {
  evenement.waitUntil(
    (async () => {
      const cles = await caches.keys();
      await Promise.all(
        cles
          .filter((cle) => cle.startsWith(PREFIXE) && cle !== NOM_CACHE)
          .map((cle) => caches.delete(cle)),
      );
      await clients.claim();
    })(),
  );
});

self.addEventListener('fetch', (evenement) => {
  const { request } = evenement;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== self.location.origin) return;
  if (request.mode === 'navigate' && (url.pathname === '/' || url.pathname === '/index.html')) {
    evenement.respondWith(
      (async () => {
        try {
          const reponse = await fetch(request, { signal: AbortSignal.timeout(3500) });
          if (reponse.status < 500) return reponse;
        } catch {
          // La version compilée reste disponible si la navigation échoue.
        }
        const cache = await caches.open(NOM_CACHE);
        return (await cache.match('/')) ?? Response.error();
      })(),
    );
  } else if (RESSOURCES.has(url.pathname)) {
    evenement.respondWith(
      (async () => {
        const cache = await caches.open(NOM_CACHE);
        return (await cache.match(url.pathname)) ?? fetch(request);
      })(),
    );
  }
});
