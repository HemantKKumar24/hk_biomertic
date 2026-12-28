/* TMF Gym Portal Service Worker
 * Security rule: NEVER cache /api/*, authenticated portals, QR credentials, or mutating requests.
 * Only static public shell assets and the offline fallback page are cached.
 */
const CACHE_NAME = "tmf-static-v1";
const PRECACHE_URLS = [
  "/offline.html",
  "/icons/icon-192.png",
  "/icons/icon-512.png",
  "/icons/apple-touch-icon.png",
  "/favicon.svg",
];

const PRIVATE_PATH_PREFIXES = [
  "/api/",
  "/auth/",
  "/user",
  "/admin",
  "/super-admin",
  "/scanner",
  "/login",
  "/set-password",
  "/reset-password",
  "/forgot-password",
  "/request-account",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key !== CACHE_NAME)
            .map((key) => caches.delete(key))
        )
      )
      .then(() => self.clients.claim())
  );
});

function isStaticAsset(pathname) {
  return (
    pathname.startsWith("/_next/static/") ||
    pathname.startsWith("/icons/") ||
    pathname === "/favicon.svg" ||
    pathname === "/offline.html" ||
    pathname.startsWith("/images/")
  );
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Never intercept or cache API calls or private portal data
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/auth/")) {
    return;
  }

  // Navigation requests: always network-first, fall back to offline page if disconnected
  if (request.mode === "navigate") {
    if (PRIVATE_PATH_PREFIXES.some((p) => url.pathname.startsWith(p))) {
      event.respondWith(
        fetch(request).catch(() => caches.match("/offline.html"))
      );
      return;
    }
    event.respondWith(
      fetch(request).catch(() => caches.match("/offline.html"))
    );
    return;
  }

  // Static immutable assets: cache-first with safe network backfill
  if (isStaticAsset(url.pathname)) {
    event.respondWith(
      caches.match(request).then((cached) => {
        if (cached) return cached;
        return fetch(request).then((resp) => {
          if (resp && resp.ok && resp.type === "basic") {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)).catch(() => {});
          }
          return resp;
        });
      })
    );
  }
});
