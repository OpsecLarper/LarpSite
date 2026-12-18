# LARP Games

A game site you can run on your own computer or host for free on GitHub Pages.

## Play locally
- Windows: double-click `start.bat`
- Mac/Linux: `./start.sh` (or `python3 server.py`)
- It opens http://localhost:8000. Refresh after adding games.

## Add a game
- Single-file game: `games/snake.html`
- Game with assets: `games/space-shooter/index.html` (plus its files)
- Optional cover: `games/snake.png`, or `cover.png` inside the game's folder
  (also works: thumbnail / thumb / icon / screenshot). Wide images (about 640x400) look best.

**Games of any size work.** Files over 24 MB are split automatically (see below).

## Put it on GitHub Pages
1. Run `build.bat` (or `./build.sh`). `start.bat` also does this every time it starts.
2. Commit and push with **GitHub Desktop** (or git). Don't use the GitHub website's
   drag-and-drop uploader: it ignores `.gitignore` and stops at 25 MB per file.
3. First time only: on GitHub open the repo → **Settings → Pages** → Source: **Deploy from a branch**,
   Branch: **main**, folder **/ (root)** → Save. The site appears at
   `https://<your-username>.github.io/<repo-name>/` after a minute or two.

Repeat steps 1 and 2 whenever you add or change games.

### How big games work
GitHub won't take files over 100 MB, and its website uploader stops at 25 MB. So `build.py`:
- cuts every file over 24 MB in `games/` and `backgrounds/` into `.part001`, `.part002`… pieces,
- lists them in `split.json`, and adds the original big files to `.gitignore` so they aren't uploaded,
- writes `games.json` / `backgrounds.json` (GitHub Pages can't run `server.py` to list folders),
- creates `.nojekyll` (otherwise GitHub hides folders that start with `_`).

In the browser, `sw.js` (a service worker) joins the pieces back together the moment a game asks
for the file, so games never need editing. It also unzips split `.gz` files (Unity "gzip" builds).
Keep the original files on your computer: the build makes new pieces from them.

### Limits to know
- A GitHub Pages site is limited to about **1 GB** in total and about 100 GB of downloads a month.
  `build.py` warns you when you get close.
- To go past 1 GB, put more games in a second repo (or a file host such as Cloudflare R2) and
  list them in `external-games.json`:
  ```json
  [
    { "title": "Big Game", "url": "https://you.github.io/games-2/big-game/index.html",
      "cover": "https://you.github.io/games-2/big-game/cover.png" }
  ]
  ```
  (Games in another repo need their own files under 25 MB, or a copy of `sw.js` + `build.py` there.)
- Unity games built with **Brotli** (`.br`) compression won't load on GitHub Pages. Rebuild them
  with **Gzip** or **Disabled** compression (or "Decompression Fallback" on).
- GitHub Pages is case-sensitive: `Game.html` and `game.html` are different files there.

## Customize (🎨 button)
- Backdrop: built-in wallpapers, 8 gradients, or upload your own picture / GIF / MP4 / WebM,
  or paste a link. Darken, blur and colour sliders.
- Themes: Glass Night, Aurora, Sunset, Sakura, Ocean, Terminal, Cozy, Playful.
- Style: frosted-glass opacity & frost, accent colour, corner roundness, light panels, slim scrollbars.
- Fonts: 10 built-in fonts or any font on your PC, plus a separate code font and text size.
- Extras: your own CSS, share themes with a copy/paste code, reset.
- Drag the panel by its title bar; resize it from the bottom-right corner.

Add built-in backgrounds by dropping images, GIFs, MP4 or WebM videos into `backgrounds/`.
Use H.264 MP4 or WebM so videos play in every browser.

## Tab name & icon (⚙ button)
Pick a preset (LARP Games, Google, Gmail, Drive, Classroom, MathXL), type your own name,
and paste an image link or upload an image for the icon.

## Secret key (fake page)
Press Ctrl + L anywhere, even while playing, to cover the screen with a fake page matching
your tab preset. Press it again to go back. Does nothing on the LARP Games preset.
Change the key in the ⚙ panel. The MathXL page is the screenshot in `fakes/mathxl.webp`.
