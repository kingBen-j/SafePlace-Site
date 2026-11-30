/* ══════════════════════════════════════════════
   SafePlace — Service Worker (PWA)
   Bump CACHE_VERSION when static assets change meaningfully.
══════════════════════════════════════════════ */
const CACHE_VERSION = 'sp-v2';
const STATIC_CACHE   = CACHE_VERSION + '-static';
const PAGES_CACHE     = CACHE_VERSION + '-pages';
const OFFLINE_URL     = '/static/offline.html';

const PRECACHE_ASSETS = [
  '/static/css/main.css',
  '/static/css/3d.css',
  '/static/js/main.js',
  '/static/js/player.js',
  '/static/js/3d-effects.js',
  '/static/js/volume-boost.js',
  '/static/js/particles.js',
  '/static/img/logo-sm.png',
  '/static/img/favicon/favicon-192.png',
  '/static/site.webmanifest',
  OFFLINE_URL,
];

// Chemins jamais mis en cache : API, admin, médias volumineux, comptes.
// Les routes d'authentification sont exclues pour éviter qu'un accroc réseau
// transitoire ne déclenche le repli hors-ligne au lieu de la vraie requête
// (ex : la déconnexion semblait échouer avec "Pas de connexion internet").
const BYPASS_PATTERNS = [
  /^\/api\//,
  /^\/media\//,
  /^\/gestion-[^/]+\//, // URL secrète de l'admin Django
  /^\/connexion\/$/,
  /^\/deconnexion\/$/,
  /^\/inscription\/$/,
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then((cache) => cache.addAll(PRECACHE_ASSETS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys
        .filter((key) => key.startsWith('sp-') && key !== STATIC_CACHE && key !== PAGES_CACHE)
        .map((key) => caches.delete(key))
    )).then(() => self.clients.claim())
  );
});

function shouldBypass(url) {
  return BYPASS_PATTERNS.some((re) => re.test(url.pathname));
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  const url = new URL(req.url);

  // On ne gère que le GET, même origine.
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  if (shouldBypass(url)) return;

  // Navigation (chargement de page) : réseau d'abord, cache en repli, page hors-ligne en dernier recours.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(PAGES_CACHE).then((cache) => cache.put(req, copy));
          return res;
        })
        .catch(() => caches.match(req).then((cached) => cached || caches.match(OFFLINE_URL)))
    );
    return;
  }

  // Fichiers statiques : cache d'abord, revalidation en arrière-plan (stale-while-revalidate).
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      caches.open(STATIC_CACHE).then((cache) => cache.match(req).then((cached) => {
        const network = fetch(req).then((res) => {
          cache.put(req, res.clone());
          return res;
        }).catch(() => cached);
        return cached || network;
      }))
    );
    return;
  }

  // Le reste (pages secondaires, requêtes ponctuelles) : réseau d'abord, cache en repli.
  event.respondWith(
    fetch(req)
      .then((res) => {
        const copy = res.clone();
        caches.open(PAGES_CACHE).then((cache) => cache.put(req, copy));
        return res;
      })
      .catch(() => caches.match(req))
  );
});
