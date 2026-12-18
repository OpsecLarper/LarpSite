/*
 * LARP Games service worker.
 *
 * GitHub (and Cloudflare Pages) limit how big a single file can be, so build.py cuts big
 * files into parts:  game.data -> game.data.part001, game.data.part002, ...
 * and lists them in split.json. When a game asks for game.data, this worker
 * fetches the parts and hands the game one joined file, so games never need editing.
 * Everything else goes straight to the network untouched.
 */
const SCOPE = new URL(self.registration.scope);
let manifest = null, loadedAt = 0, loading = null;

function getManifest() {
  if (manifest && Date.now() - loadedAt < 30000) return Promise.resolve(manifest);
  return loading ||= fetch(new URL("split.json", SCOPE), { cache: "no-store" })
    .then(r => (r.ok ? r.json() : { files: {} }))
    .catch(() => manifest || { files: {} })
    .then(m => { manifest = m && m.files ? m : { files: {} }; loadedAt = Date.now(); loading = null; return manifest; });
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(Promise.all([self.clients.claim(), getManifest()])));

const enc = rel => rel.split("/").map(encodeURIComponent).join("/");

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== SCOPE.origin || !url.pathname.startsWith(SCOPE.pathname)) return;
  let rel;
  try { rel = decodeURIComponent(url.pathname.slice(SCOPE.pathname.length)); } catch { return; }
  if (!rel || rel === "split.json" || /\.part\d{3}$/.test(rel)) return;
  // fast path: manifest already loaded and this file isn't split -> don't touch it
  if (manifest && Date.now() - loadedAt < 30000 && !manifest.files[rel]) return;
  e.respondWith(handle(req, rel));
});

async function handle(req, rel) {
  const info = (await getManifest()).files[rel];
  if (!info) return fetch(req);
  // If the whole file is there (e.g. running on localhost), just use it.
  try {
    const r = await fetch(info.gzip ? new Request(req, { headers: {} }) : req);
    if (r.ok || r.status === 206) return info.gzip ? gunzip(r.body, info) : r;
  } catch {}
  return fromParts(req, rel, info);
}

function gunzip(body, info) {
  if (typeof DecompressionStream !== "function") return new Response(body, { headers: { "Content-Type": info.type || "application/octet-stream" } });
  return new Response(body.pipeThrough(new DecompressionStream("gzip")),
    { headers: { "Content-Type": info.innerType || "application/octet-stream", "Cache-Control": "no-cache" } });
}

function fromParts(req, rel, info) {
  const size = info.size, ps = info.partSize;
  const partUrl = i => new URL(enc(rel) + ".part" + String(i + 1).padStart(3, "0"), SCOPE);

  // Range requests (videos, some loaders)
  let start = 0, end = size - 1, status = 200;
  const m = !info.gzip && /^bytes=(\d*)-(\d*)$/.exec((req.headers.get("range") || "").trim());
  if (m && (m[1] || m[2])) {
    if (m[1] === "") start = Math.max(0, size - Number(m[2]));
    else { start = Number(m[1]); if (m[2]) end = Math.min(Number(m[2]), size - 1); }
    if (start >= size || start > end) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${size}` } });
    status = 206;
  }

  const first = Math.floor(start / ps), last = Math.floor(end / ps);
  let i = first, next = null;
  const get = n => fetch(partUrl(n)).then(r => {
    if (!r.ok) throw new Error(`Missing ${rel} part ${n + 1} (HTTP ${r.status})`);
    return r.arrayBuffer();
  });
  let body = new ReadableStream({
    async pull(ctrl) {
      if (i > last) return ctrl.close();
      try {
        const buf = new Uint8Array(await (next || get(i)));
        next = i + 1 <= last ? get(i + 1) : null;   // download the next part while this one is used
        next?.catch(() => {});
        const base = i * ps;
        ctrl.enqueue(buf.subarray(Math.max(0, start - base), Math.min(buf.length, end - base + 1)));
        i++;
      } catch (err) { ctrl.error(err); }
    }
  });

  const headers = { "Content-Type": info.type || "application/octet-stream", "Accept-Ranges": "bytes", "Cache-Control": "no-cache" };
  if (info.gzip && typeof DecompressionStream === "function") {
    // what a server's "Content-Encoding: gzip" would have done (Unity .gz builds)
    body = body.pipeThrough(new DecompressionStream("gzip"));
    headers["Content-Type"] = info.innerType || "application/octet-stream";
  } else {
    headers["Content-Length"] = String(end - start + 1);
    if (status === 206) headers["Content-Range"] = `bytes ${start}-${end}/${size}`;
  }
  return new Response(body, { status, headers });
}
