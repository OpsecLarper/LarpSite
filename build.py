#!/usr/bin/env python3
"""Get LARP Games ready to upload to GitHub Pages.

Run it before every upload (start.bat / start.sh also run it automatically):
    python3 build.py              # split files over 24 MB
    python3 build.py --part-mb 95 # bigger parts (only if you never use the GitHub website uploader)

What it does:
  1. Writes games.json and backgrounds.json, because GitHub Pages can't run server.py to list folders.
  2. Splits every file bigger than the limit inside games/ and backgrounds/ into
     .part001, .part002, ... files and lists them in split.json. sw.js joins them
     back together in the browser, so games load normally.
  3. Adds the original big files to .gitignore so git / GitHub Desktop skip them
     (GitHub refuses files over 100 MB, and its website uploader stops at 25 MB).
  4. Makes sure .nojekyll exists (GitHub Pages hides folders starting with "_" otherwise).
"""
import argparse, json, mimetypes, os, re, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import server  # noqa: E402  (reuses the same game/background listing as the local server)

SPLIT_DIRS = ("games", "backgrounds")
PART_RE = re.compile(r"\.part\d{3}$")
GITIGNORE = os.path.join(ROOT, ".gitignore")
BEGIN, END = "# >>> big files split by build.py (do not edit) >>>", "# <<< big files split by build.py <<<"
STATIC_IGNORES = ["__pycache__/", "*.pyc", "game-site.zip", ".DS_Store", "Thumbs.db"]
TYPES = {".wasm": "application/wasm", ".js": "text/javascript", ".mjs": "text/javascript", ".json": "application/json",
         ".data": "application/octet-stream", ".unityweb": "application/octet-stream", ".pck": "application/octet-stream",
         ".mp4": "video/mp4", ".webm": "video/webm", ".webp": "image/webp", ".html": "text/html", ".htm": "text/html"}
GITHUB_PAGES_LIMIT = 1024 ** 3


def ctype(name):
    ext = os.path.splitext(name)[1].lower()
    return TYPES.get(ext) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def parts_of(path):
    folder, base = os.path.split(path)
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return []
    return sorted(os.path.join(folder, n) for n in names if n.startswith(base + ".part") and PART_RE.search(n) and n[:-8] == base)


def is_gzip(path):
    try:
        with open(path, "rb") as f:
            return f.read(2) == b"\x1f\x8b"
    except OSError:
        return False


def split_file(path, part_size, log):
    size = os.path.getsize(path)
    n = (size + part_size - 1) // part_size
    for old in parts_of(path):
        os.remove(old)
    with open(path, "rb") as src:
        for i in range(n):
            with open(f"{path}.part{i + 1:03d}", "wb") as dst:
                left = part_size
                while left:
                    chunk = src.read(min(left, 4 * 1024 * 1024))
                    if not chunk:
                        break
                    dst.write(chunk)
                    left -= len(chunk)
    log(f"  split  {rel(path)}  ({size / 1024 ** 2:.1f} MB -> {n} parts)")
    return n


def run(part_mb=24.0, quiet=False):
    log = (lambda *a: None) if quiet else print
    part_size = int(part_mb * 1024 * 1024)
    manifest_path = os.path.join(ROOT, "split.json")
    try:
        with open(manifest_path) as f:
            old = json.load(f).get("files", {})
    except (OSError, ValueError):
        old = {}

    files, keep_parts = {}, set()
    for top in SPLIT_DIRS:
        base = os.path.join(ROOT, top)
        os.makedirs(base, exist_ok=True)
        for folder, dirs, names in os.walk(base):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in names:
                path = os.path.join(folder, name)
                if PART_RE.search(name) or name.startswith(".") or os.path.getsize(path) <= part_size:
                    continue
                r, st = rel(path), os.stat(path)
                prev = old.get(r)
                parts = parts_of(path)
                same = (prev and prev.get("size") == st.st_size and prev.get("mtime") == int(st.st_mtime)
                        and prev.get("partSize") == part_size and len(parts) == prev.get("parts"))
                n = prev["parts"] if same else split_file(path, part_size, log)
                entry = {"size": st.st_size, "mtime": int(st.st_mtime), "partSize": part_size, "parts": n, "type": ctype(name)}
                # Unity-style "file.data.gz": hand the game the unzipped bytes, like a real server would
                if name.lower().endswith(".gz") and is_gzip(path):
                    entry.update(gzip=True, innerType=ctype(name[:-3]))
                files[r] = entry
                keep_parts.update(parts_of(path))

    # remove leftover parts of files that were deleted or got small again
    removed = 0
    for top in SPLIT_DIRS:
        for folder, dirs, names in os.walk(os.path.join(ROOT, top)):
            for name in names:
                p = os.path.join(folder, name)
                if PART_RE.search(name) and p not in keep_parts and rel(p[:-8]) not in files:
                    os.remove(p)
                    removed += 1
    if removed:
        log(f"  removed {removed} old part file(s)")

    with open(manifest_path, "w") as f:
        json.dump({"partSize": part_size, "files": files}, f, indent=1, sort_keys=True)

    games = server.list_games()
    with open(os.path.join(ROOT, "games.json"), "w") as f:
        json.dump(games, f, indent=1)
    with open(os.path.join(ROOT, "backgrounds.json"), "w") as f:
        json.dump(server.list_backgrounds(), f, indent=1)

    write_gitignore(sorted(files))
    open(os.path.join(ROOT, ".nojekyll"), "a").close()

    published = published_size(set(files))
    log(f"Games: {len(games)}   Split files: {len(files)}   Upload size: {published / 1024 ** 2:,.0f} MB")
    if published > GITHUB_PAGES_LIMIT * 0.9:
        log("  WARNING: GitHub Pages sites are limited to about 1 GB. Put some games in a second repo "
            "(or another host) and list them in external-games.json.")
    return {"games": len(games), "split": len(files), "bytes": published}


def git_escape(r):
    r = re.sub(r"([\\*?\[\]!#])", r"\\\1", r)
    return "/" + (r[:-1] + "\\ " if r.endswith(" ") else r)


def write_gitignore(big):
    try:
        with open(GITIGNORE) as f:
            text = f.read()
    except FileNotFoundError:
        text = ""
    text = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", "", text, flags=re.S).rstrip("\n")
    lines = text.split("\n") if text else []
    for s in STATIC_IGNORES:
        if s not in lines:
            lines.append(s)
    block = [BEGIN, "# These are uploaded as .partNNN pieces instead.", *map(git_escape, big), END]
    with open(GITIGNORE, "w") as f:
        f.write("\n".join(lines + [""] + block) + "\n")


def published_size(skip):
    total = 0
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            p = os.path.join(folder, name)
            if rel(p) not in skip and not name.endswith((".pyc", ".zip")):
                total += os.path.getsize(p)
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--part-mb", type=float, default=24.0, help="split files bigger than this many MB (default 24)")
    a = ap.parse_args()
    if not 1 <= a.part_mb <= 95:
        sys.exit("--part-mb must be between 1 and 95")
    print("Getting LARP Games ready for GitHub Pages…")
    run(a.part_mb)
    print("Done. Commit and push with GitHub Desktop (or git).")
