// Keeps a copy of the shopping list on the phone, so it opens without
// a signal. It asks the site first, and uses the copy only when there
// is no answer. It looks after /list and no other page.
const STORE = "shopping-list-1";
const MOST_LISTS = 4;
// In a shop a weak signal can hang for a minute. Do not wait for it.
const PATIENCE = 4000;
const PARTS = [
  "/static/style.css",
  "/static/shop.js",
  "/static/copy.js",
  "/static/icon.svg",
  "/static/vendor/htmx.min.js",
  "/static/fonts/bricolage-grotesque.woff2",
  "/static/fonts/atkinson-400.woff2",
  "/static/fonts/atkinson-700.woff2",
];
let weakUntil = 0;

self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(STORE).then((store) => store.addAll(PARTS)));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name !== STORE) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const { origin, pathname } = new URL(request.url);
  if (request.method !== "GET" || origin !== self.location.origin) return;
  if (pathname === "/list" || pathname.startsWith("/static/")) {
    event.respondWith(answer(event, pathname === "/list"));
  }
});

async function answer(event, isList) {
  const store = await caches.open(STORE);
  const saved = await store.match(event.request, { ignoreVary: true });
  const fresh = fetch(event.request);
  event.waitUntil(
    fresh.then((reply) => keep(store, event.request.url, reply, isList))
      .catch(() => {}),
  );
  if (!saved) {
    return isList ? fresh.catch(noCopy) : fresh;
  }
  // After one failure, take fonts and styles from the copy at once.
  // The list always gets its chance, as the signal may be back.
  const wait = !isList && Date.now() < weakUntil ? 0 : PATIENCE;
  const first = await Promise.race([
    fresh.catch(() => null),
    new Promise((done) => setTimeout(done, wait, null)),
  ]);
  // A site that is restarting answers with an error of 500 or more.
  if (first && first.status < 500) {
    weakUntil = 0;
    return first;
  }
  weakUntil = Date.now() + 15000;
  if (!isList) return saved;
  const headers = new Headers(saved.headers);
  headers.set("X-Saved-Copy", "1");
  return new Response(saved.body, { headers });
}

async function keep(store, url, reply, isList) {
  if (reply.ok && !reply.redirected) {
    // Copy before waiting for anything, while it is still unread.
    await store.put(url, reply.clone());
  } else if (isList && reply.type === "opaqueredirect") {
    // Signed out. Nobody else should find the list here.
    await forget(store, 0);
  }
  if (isList) await forget(store, MOST_LISTS);
}

// Drop the oldest lists, but this week's (plain /list) last of all.
async function forget(store, most) {
  const lists = (await store.keys())
    .filter((request) => new URL(request.url).pathname === "/list")
    .sort((a, b) => b.url.includes("?") - a.url.includes("?"));
  for (const old of lists.slice(0, Math.max(0, lists.length - most))) {
    await store.delete(old, { ignoreVary: true });
  }
}

function noCopy() {
  return new Response(
    "<!doctype html><html lang=en><meta charset=utf-8>" +
      "<meta name=viewport content='width=device-width'>" +
      "<title>No connection</title><h1>No connection</h1>" +
      "<p>This week's list is not saved on this phone. Try again when you have a signal.</p>",
    { status: 503, headers: { "Content-Type": "text/html" } },
  );
}
