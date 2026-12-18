#!/usr/bin/env python3
"""Tiny local server for LARP Games.

Run:  python3 server.py        (then open http://localhost:8000)
      python3 server.py 9000   (use a different port)

Drop games into the  games/  folder, either as:
  games/snake.html                 (a single-file game)
  games/space-shooter/index.html   (a game folder with its own assets)
Optional cover image: games/snake.png  or  games/space-shooter/cover.png

Drop wallpapers (images, GIFs, MP4 or WebM videos) into  backgrounds/
and they show up as built-in backdrops in the Customize panel.

Games hosted somewhere else (another repo, a file host) can be listed in
external-games.json:  [{"title": "Big Game", "url": "https://.../index.html", "cover": "https://.../cover.png"}]

On start it also runs build.py, so games.json / split.json are always ready to upload.
"""
import http.server, json, os, re, sys, urllib.parse, webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
GAMES = os.path.join(ROOT, "games")
BACKGROUNDS = os.path.join(ROOT, "backgrounds")
IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
VID_EXT = (".mp4", ".webm")
COVER_NAMES = ("cover", "thumbnail", "thumb", "icon", "screenshot")


def pretty(name):
    name = os.path.splitext(name)[0].replace("_", " ").replace("-", " ")
    return " ".join(w[:1].upper() + w[1:] for w in name.split())


def find_image(folder, stems):
    for stem in stems:
        for ext in IMG_EXT:
            p = os.path.join(folder, stem + ext)
            if os.path.isfile(p):
                return os.path.relpath(p, ROOT).replace(os.sep, "/")
    return None


def list_games():
    os.makedirs(GAMES, exist_ok=True)
    games = []
    for entry in sorted(os.listdir(GAMES), key=str.lower):
        if entry.startswith("."):
            continue
        full = os.path.join(GAMES, entry)
        if os.path.isfile(full) and entry.lower().endswith((".html", ".htm")):
            stem = os.path.splitext(entry)[0]
            games.append({
                "id": stem,
                "title": pretty(entry),
                "url": "games/" + urllib.parse.quote(entry),
                "cover": find_image(GAMES, [stem]),
                "added": os.path.getmtime(full),
            })
        elif os.path.isdir(full):
            htmls = [f for f in os.listdir(full) if f.lower().endswith((".html", ".htm"))]
            if not htmls:
                continue
            main = next((f for f in htmls if f.lower() in ("index.html", "index.htm")), None)
            main = main or sorted(htmls, key=str.lower)[0]
            games.append({
                "id": entry,
                "title": pretty(entry),
                "url": "games/" + urllib.parse.quote(entry) + "/" + urllib.parse.quote(main),
                "cover": find_image(full, COVER_NAMES + (entry,)),
                "added": os.path.getmtime(full),
            })
    for g in games:
        if g["cover"]:
            g["cover"] = urllib.parse.quote(g["cover"])
    return games + list_external()


def list_external():
    path = os.path.join(ROOT, "external-games.json")
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
    except (OSError, ValueError) as e:
        print(f"external-games.json has a mistake in it, skipping it: {e}")
        return []
    out = []
    for i, g in enumerate(items if isinstance(items, list) else []):
        if not isinstance(g, dict) or not g.get("url"):
            continue
        title = str(g.get("title") or pretty(g["url"].rstrip("/").split("/")[-1]) or f"Game {i + 1}")
        out.append({"id": "ext-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-"),
                    "title": title, "url": g["url"], "cover": g.get("cover"), "added": g.get("added", 0)})
    return out


def list_backgrounds():
    os.makedirs(BACKGROUNDS, exist_ok=True)
    out = []
    for entry in sorted(os.listdir(BACKGROUNDS), key=str.lower):
        low = entry.lower()
        if entry.startswith(".") or not low.endswith(IMG_EXT + VID_EXT):
            continue
        out.append({
            "name": pretty(entry),
            "url": "backgrounds/" + urllib.parse.quote(entry),
            "kind": "video" if low.endswith(VID_EXT) else "image",
        })
    return out


class LimitedFile:
    """File wrapper that stops after `left` bytes (for Range requests)."""
    def __init__(self, f, left):
        self.f, self.left = f, left

    def read(self, n=-1):
        if self.left <= 0:
            return b""
        n = self.left if n < 0 else min(n, self.left)
        data = self.f.read(n)
        self.left -= len(data)
        return data

    def close(self):
        self.f.close()


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".mp4": "video/mp4", ".webm": "video/webm", ".webp": "image/webp",
                      ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def send_json(self, data):
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = self.path.split("?")[0]
        if route == "/api/games":
            self.send_json(list_games())
        elif route == "/api/backgrounds":
            self.send_json(list_backgrounds())
        else:
            super().do_GET()

    # Range support so videos can loop/seek smoothly in every browser
    def send_head(self):
        rng = self.headers.get("Range")
        path = self.translate_path(self.path)
        if not rng or not os.path.isfile(path):
            return super().send_head()
        m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
        if not m or m.groups() == ("", ""):
            return super().send_head()
        size = os.path.getsize(path)
        start, end = m.groups()
        if start == "":
            start, end = max(0, size - int(end)), size - 1
        else:
            start, end = int(start), (int(end) if end else size - 1)
        end = min(end, size - 1)
        if start >= size or start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return None
        f = open(path, "rb")
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        return LimitedFile(f, end - start + 1)

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def log_message(self, *a):
        pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # browsers cancel video requests all the time; don't spam the console
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    os.makedirs(GAMES, exist_ok=True)
    os.makedirs(BACKGROUNDS, exist_ok=True)
    try:
        import build
        info = build.run(quiet=True)
        print(f"Ready for GitHub: {info['games']} games, {info['split']} big file(s) split into parts.")
    except Exception as e:  # never stop the local site from starting
        print(f"(Skipped the GitHub prep step: {e})")
    srv = Server(("127.0.0.1", port), Handler)
    url = f"http://localhost:{port}"
    print(f"LARP Games running at {url}  (Ctrl+C to stop)")
    print(f"Games folder:       {GAMES}")
    print(f"Backgrounds folder: {BACKGROUNDS}")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
