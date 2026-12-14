const CACHE_NAME = 'lunar-echo-offline-v1';

const PRECACHE_URLS = [
  '/',
  '/mission-console',
  '/index.html',
  '/manifest.webmanifest',
  '/icons/lunar-echo-icon.svg',
  '/assets/lunar-crater-boulder-dem.png',
  '/assets/landing-uncertainty-descent.jpg',
  '/assets/landing-uncertainty-heatmap.jpg',
  '/assets/plume-hazards-scene.jpg',
  '/assets/plume-exposure-heatmap.jpg',
  '/assets/limited-communication.jpg',
  '/assets/lunar-south-pole-earth.png',
  '/assets/lunar-surface-closeup.png',
  '/assets/lunar-plume-dust.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(async (cache) => {
      let urls = [...PRECACHE_URLS];
      try {
        const manifestRes = await fetch('/precache-manifest.json', { cache: 'reload' });
        const contentType = manifestRes.headers.get('content-type') || '';
        if (manifestRes.ok && contentType.includes('application/json')) {
          const buildAssets = await manifestRes.json();
          if (Array.isArray(buildAssets)) {
            urls = Array.from(new Set([...urls, ...buildAssets]));
          }
        }
      } catch {
        // Dev mode does not emit precache-manifest.json
      }

      await Promise.allSettled(
        urls.map(async (url) => {
          try {
            const response = await fetch(url, { cache: 'reload' });
            if (response.ok) {
              await cache.put(url, response);
            }
          } catch {
            // Skip unreachable URLs during offline install
          }
        })
      );
    })
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)))
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);

  // Never intercept cross-origin requests or local backend API probes
  if (url.origin !== self.location.origin || url.pathname.startsWith('/api/')) {
    return;
  }

  // SPA navigation requests: try network first so fresh builds update, fall back to cached shell offline
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const clone = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, clone));
          }
          return response;
        })
        .catch(async () => {
          const cache = await caches.open(CACHE_NAME);
          return (
            (await cache.match(request)) ||
            (await cache.match('/mission-console')) ||
            (await cache.match('/')) ||
            (await cache.match('/index.html'))
          );
        })
    );
    return;
  }

  // Static bundled assets & local imagery: cache-first with background refresh
  const isStaticAsset =
    url.pathname.startsWith('/assets/') ||
    url.pathname.startsWith('/icons/') ||
    url.pathname === '/manifest.webmanifest';

  if (isStaticAsset) {
    event.respondWith(
      caches.open(CACHE_NAME).then(async (cache) => {
        const cached = await cache.match(request);
        const networkPromise = fetch(request)
          .then((response) => {
            if (response.ok) {
              cache.put(request, response.clone());
            }
            return response;
          })
          .catch(() => undefined);

        return cached || (await networkPromise) || Response.error();
      })
    );
    return;
  }

  // Other same-origin requests (e.g., dev modules): network-first with cache fallback
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, clone));
        }
        return response;
      })
      .catch(async () => {
        const cache = await caches.open(CACHE_NAME);
        return (await cache.match(request)) || Response.error();
      })
  );
});
