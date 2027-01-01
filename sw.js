// KanjiMaster Service Worker
// リリースのたびに VERSION を上げること。sw.js のバイト差分が
// 更新検知（バナー表示）のトリガーになる。index.html だけ変えて
// VERSION を上げ忘れると、開きっぱなしのページに通知が出ない。
const VERSION = "2027-01-01-2";
const CACHE = "KanjiMaster-pwa-" + VERSION;
const SHELL = ["./", "./index.html", "./manifest.webmanifest", "./icon.svg"];

self.addEventListener("install", e => {
  // skipWaiting はしない。新版は待機状態になり、ページ側の
  // 「更新する」ボタン（SKIP_WAITING メッセージ）で切り替わる。
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)));
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("message", e => {
  if (!e.data) return;
  if (e.data.type === "SKIP_WAITING") self.skipWaiting();
  if (e.data.type === "GET_VERSION" && e.ports && e.ports[0]) {
    e.ports[0].postMessage({ version: VERSION });
  }
});

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  if (req.mode === "navigate") {
    // network-first: 古い index.html が張り付かないようにする
    e.respondWith(
      fetch(req)
        .then(r => { const c = r.clone(); caches.open(CACHE).then(x => x.put("./index.html", c)); return r; })
        .catch(() => caches.match("./index.html"))
    );
    return;
  }
  // シェル（manifest/icon）だけ network-first＋キャッシュ fallback。
  // それ以外（payload.js 等）は素通しし、古い版を掴まない。
  const path = new URL(req.url).pathname;
  if (SHELL.some(s => s !== "./" && path.endsWith(s.slice(1)))) {
    e.respondWith(
      fetch(req)
        .then(r => { if (r.ok) { const c = r.clone(); caches.open(CACHE).then(x => x.put(req, c)); } return r; })
        .catch(() => caches.match(req))
    );
  }
});
