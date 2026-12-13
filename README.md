# colinde.net — Colinde

A static "shuffle radio" for Romanian Christmas carols (colinde), built with
[Zola](https://www.getzola.org/). Each track is an episode page with an audio
player and (where detected) auto-transcribed lyrics; the homepage shuffles all
episodes into a continuous radio with a lazy-loaded lyrics panel.

- **Site:** https://colinde.net (static HTML, served through Cloudflare)
- **Audio:** Cloudflare R2, presented **same-origin** at `https://colinde.net/media/*`
  via a small Worker (see [Media hosting](#media-hosting))

---

## Architecture at a glance

```
videos ──generate.sh──▶ static/audio/*.mp3 + content/*.md ──transcribe.py──▶ lyrics + score in *.md
                                                   │
                                                   ▼
                                          zola build ──▶ public/ ──deploy.sh(rsync)──▶ origin server ──▶ Cloudflare ──▶ colinde.net
                                                                                                            ▲
                                    R2 bucket ──▶ media.colinde.net ──Worker(/media/*)─────────────────────┘  (audio, same-origin)
```

- **`generate.sh`** — turns new source videos into MP3s + episode markdown.
  Incremental: re-run it whenever you add videos.
- **`transcribe.py`** — detects vocals, transcribes lyrics, writes a quality
  score into each episode's frontmatter and body.
- **`zola build`** — renders `content/` + `templates/` into `public/`.
- **`deploy.sh`** — rsyncs `public/` to the origin server behind Cloudflare.
- **Cloudflare Worker** (`cloudflare/`) — serves the R2 audio under the main
  origin so playback survives a locked mobile screen (see below).

---

## Prerequisites

| Tool | Used by | Install |
|------|---------|---------|
| **Zola** ≥ 0.17 (built with 0.23.6) | build/preview | native binary from getzola.org or your distro's package (`pacman -S zola`, `brew install zola`) |
| **ffmpeg / ffprobe** | `generate.sh` | `sudo apt install ffmpeg` |
| **perl** + `Unicode::Normalize` | `generate.sh` (slug diacritics) | usually preinstalled; `sudo apt install perl` |
| **uv** | `transcribe.py` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| **rsync + ssh** | `deploy.sh` | preinstalled on most Linux |
| **wrangler** (optional) | deploy the Cloudflare Worker | `npm i -g wrangler` or `npx wrangler …` (or use the CF dashboard) |

> Zola is invoked below (and by `deploy.sh`) as plain `zola`, so it must be on
> your `PATH`.

---

## Repository layout

```
content/           1220+ episode markdown files (frontmatter + transcript block)
templates/         Zola templates (adapted from the SimplePod theme — see Credits)
  base.html          Shared page shell: head, nav, footer, analytics
  index.html         Homepage: shuffle radio, single shared player, lazy lyrics
  page.html          Episode page: player, download links, lyric-correction note
static/
  audio/*.mp3        Local copy of the audio (NOT the served copy — see Media hosting)
  style.css          Site styles (from SimplePod, modified)
  pico.min.css       Pico CSS v2.1.1 (MIT, see its header)
sass/              Extra Sass (compiled by Zola when present)
cloudflare/        Worker + wrangler config that serve R2 audio at /media/*
generate.sh        videos  -> mp3 + episode md
transcribe.py      mp3     -> lyrics + score (uv inline-script)
upload-audio.sh    static/audio/*.mp3 -> R2 bucket (new files only)
deploy.sh          public/ -> origin server
zola.toml          Zola config (base_url, media_prefix, analytics)
```

An episode markdown file looks like:

```toml
+++
title = "Colo sus"
date = 2026-12-13

[extra]
author = "Mănăstirea Cămârzani" # from a "Choir - Song" source title
audio_file = "manastirea_camarzani-colo_sus.mp3"  # media_prefix + this -> /media/…
duration = "4:47"
youtube_id = "dQw4w9WgXcQ"      # set by generate.sh; source_file = "…" if no id
transcription_score = 17        # > 0 means "has lyrics" (managed by transcribe.py)
transcription_model = "large-v3"
instrumental = false
vocal_energy = 27.3
+++

<!-- transcription:start -->
…lyrics…
<!-- transcription:end -->
```

`transcribe.py` only ever rewrites the `[extra]` keys it manages and the body
between the `transcription:start/end` markers — everything else is left byte-for-byte.

---

## Build from scratch

### 1. Generate episodes from source videos (optional — only when adding content)

Download source videos into `./input`, one at a time:

```bash
uvx --from 'yt-dlp[default]' yt-dlp --no-playlist -o 'input/%(title)s [%(id)s].%(ext)s' 'VIDEO_URL'
```

`uvx` runs the latest yt-dlp release (with its `[default]` extras, which bundle
the EJS challenge-solver scripts) instead of the distro package, which lags
behind YouTube's player changes and then fails with `n challenge solving
failed` / `HTTP Error 403`. If even the latest release fails, use the nightly:
`uvx --from 'yt-dlp[default] @ https://github.com/yt-dlp/yt-dlp-nightly-builds/releases/latest/download/yt-dlp.tar.gz' yt-dlp ...`

`--no-playlist` fetches only that video even if the URL carries a playlist id.
The `Title [id].ext` filename is what `generate.sh` expects: it strips the
`[id]` when deriving the title, and records the id to recognise the video on
later runs. yt-dlp merges best video+audio into `.webm` or `.mkv`; audio-only
`.m4a`/`.opus` downloads are picked up too.

```bash
# videos in ./input  ->  static/audio/<author>-<song>.mp3  +  content/<slug>.md
./generate.sh                       # defaults: ./input ./static/audio ./content
./generate.sh /path/to/videos       # custom input dir
```

Incremental and safe to re-run: it only adds episodes, never touches existing
ones.

- A video is skipped if some `content/*.md` already has its `youtube_id` (from
  the `[id]` in the filename) or, for files without one, its `source_file`.
- The MP3 is named `<author>-<song>.mp3`, e.g.
  `manastirea_camarzani-colo_sus.mp3`: ASCII-folded, lowercased, any other
  characters turned into `_`, so the only `-` separates author from song (no
  author: just `<song>.mp3`). If the name is taken (same choir + song again),
  it gets `_2`, `_3`, …. The name is fixed once written: fixing the title's
  diacritics later does not rename the MP3 (it is already in R2).
- Audio is stream-copied if already MP3, else re-encoded at `-q:a 0`.
- Title comes from the filename. A `Choir - Song` title (also `–` / `—`) is
  split at the first separator into `author = "Choir"` and `title = "Song"`.
  The slug (page URL) is `<author>-<song>` transliterated to `[a-z0-9-]`,
  e.g. `/manastirea-camarzani-colo-sus/` (no author: just the song). YouTube
  titles often lack diacritics: put the corrected title in `tracks.tsv` (the
  slug is the same either way). If the slug is taken (same author + song again, a section folder, or
  an old URL kept in some page's `aliases`), the new episode gets `-2`, `-3`, …
  and " (2)", " (3)", … on its title; the existing one keeps the bare name.
- **`tracks.tsv`** holds per-track settings keyed by YouTube id, re-applied
  whenever an episode is (re)generated:
  `<youtube_id> TAB <trim seconds> TAB <author> TAB <title>`. `trim` cuts that
  many seconds off the start of the MP3 (exact; e.g. the 5 s intro on the
  Hrușcă album), and author/title (with diacritics) replace what the filename
  gives. Empty field = default. Add rows *before* running `generate.sh` on new
  downloads; editing a row later only affects episodes generated afterwards.
- A yt-dlp track number like `(05⧸23)` is dropped from the title.
- Existing `.md` files (lyrics from `transcribe.py`, hand edits, `date`) and
  `.mp3` files are never overwritten. To regenerate an episode, delete its
  `.md` *and* its MP3, then run `./upload-audio.sh --prune` to remove the old
  file from R2 (otherwise the upload would skip the regenerated one, whose
  name is the same).

### 2. Transcribe lyrics + score (optional — only for new/changed episodes)

`transcribe.py` is a `uv` inline-script; `uv` auto-installs its deps
(faster-whisper, demucs, soundfile, numpy) on first run. Demucs downloads the
`htdemucs` weights to `~/.cache/torch/hub/checkpoints/` the first time.

```bash
uv run transcribe.py manastirea-camarzani-colo-sus          # one episode by md name
uv run transcribe.py manastirea_camarzani-colo_sus.mp3   # by audio filename
uv run transcribe.py --all             # everything (slow; CPU Demucs + Whisper)
uv run transcribe.py --all --only-missing   # resume: skip already-done
uv run transcribe.py manastirea-camarzani-colo-sus --model medium   # faster, lower quality
uv run transcribe.py manastirea-camarzani-colo-sus --dry-run        # print, write nothing
```

### 3. Build / preview the site

```bash
zola serve     # live-reload dev server at http://127.0.0.1:1111
zola build     # production build -> public/
```

`build` compiles Sass, renders every episode, and writes `public/` (this is what
`deploy.sh` ships).

---

## Media hosting

Audio lives in a **Cloudflare R2 bucket**, exposed at `media.colinde.net`. The
site references it via `media_prefix` in `zola.toml`:

```toml
[extra]
media_prefix = "https://colinde.net/media/"
```

Note this is the **main origin** (`colinde.net/media/…`), **not**
`media.colinde.net`. A Cloudflare Worker rewrites `/media/*` to the R2 host so
the browser treats audio as **same-origin**. This is required so the homepage can
pre-fetch the next track into the HTTP cache and keep playback alive on a locked
phone (a cross-origin fetch returns an opaque body the `<audio>` element can't
reuse).

### Upload new MP3s to R2

```bash
./upload-audio.sh --check      # how many MP3s locally vs. in the bucket
./upload-audio.sh --dry-run    # what would be uploaded
./upload-audio.sh              # upload the new ones
./upload-audio.sh --prune --dry-run   # bucket MP3s with no local copy
./upload-audio.sh --prune      # delete those from the bucket (asks first)
```

`--prune` deletes only `*.mp3` at the bucket root that are gone from
`static/audio/` *and* not referenced by any `content/*.md`. It lists them and
asks before deleting, and refuses to run if `static/audio/` has no MP3s.

Uploads only the `static/audio/*.mp3` files missing from the bucket root
(`rclone copy --ignore-existing`, never deletes). Needs the `r2` rclone remote:
setup steps are at the top of `upload-audio.sh`.
Run it after `generate.sh` and before `deploy.sh`, so new pages never point at
audio that isn't there yet.

### Deploy the Worker (one-time / on change)

The Worker + route live in `cloudflare/`.

**Via wrangler:**
```bash
cd cloudflare
npx wrangler login        # first time
npx wrangler deploy       # publishes worker + route colinde.net/media/*
```

**Or via the dashboard:** Workers & Pages → Create Worker → paste
`cloudflare/media-proxy.js` → Deploy → add Route `colinde.net/media/*` (zone
`colinde.net`).

**Verify before pointing the site at it:**
```bash
curl -I https://colinde.net/media/manastirea_camarzani-colo_sus.mp3                     # expect 200, audio/mpeg
curl -sI -H "Range: bytes=0-1023" https://colinde.net/media/manastirea_camarzani-colo_sus.mp3 | grep -i '206\|content-range'
```

> The `static/audio/*.mp3` in the repo are a **local/source copy**, not what the
> site serves (that's R2). Zola copies them into `public/audio/`, but `deploy.sh`
> excludes `/audio/` from the rsync, so they never reach the origin. Upload new
> MP3s to the R2 bucket with `./upload-audio.sh`.

---

## Deploy the site

```bash
./deploy.sh --dry-run     # show what rsync would change, no writes
./deploy.sh               # build with Zola, then rsync public/ to the origin
```

`deploy.sh` runs `zola build` then
`rsync -avz --checksum --no-times --delete` (only files whose content changed
are transferred and get a new mtime, so `Last-Modified` stays meaningful) over `ssh -p $DEPLOY_PORT` to
`ibz@$DEPLOY_HOST:/var/www/colinde.net/`. Cloudflare fronts that origin.
Host and port are read from `.env` (not committed) — copy `.env.example` to
`.env` and fill them in.

**Full deploy order when media routing changes are involved:**
1. Deploy + verify the Cloudflare Worker (above).
2. Ensure `zola.toml`'s `media_prefix` points at `https://colinde.net/media/`.
3. `./deploy.sh`.
4. Test on a phone: play a track, lock the screen, confirm it rolls through
   several tracks.

---

## Homepage playback behaviour (why the templates are custom)

`templates/index.html` implements the radio:

- **Single shared `<audio>` element.** Instead of one player per episode, one
  player is moved into the current episode and its `src` is swapped. Mobile
  browsers grant playback permission per element via user gesture, so reusing the
  one the listener unlocked is what lets the radio advance while the screen is off.
- **Next-track prefetch.** When a track starts, the next MP3 is fetched in full
  into the HTTP cache (same-origin), so the switch has no network stall — the gap
  that otherwise makes Android suspend the tab.
- **Media Session.** Lock-screen metadata + play/pause/next/prev handlers, with
  `playbackState` pinned across the track boundary so the OS keeps the session.
- **Lazy lyrics.** The homepage carries only a `data-has-lyrics` flag; when a
  track plays, its lyrics are fetched from its episode page's `.episode-content`
  and shown in a panel (the next track's are prefetched too).
- **History + replay.** Recently played episodes stay visible above the current
  one, dimmed and non-clickable, each offering a **↻ Replay** button that loads
  it back into the shared player.

`templates/page.html` (episode page) adds a **Download MP3** link, a lyric-
correction invitation (only for episodes with lyrics), a copy-link button, and an
"Option C" handoff that returns to the shuffle radio when a track finishes.

---

## Credits

The templates and styles started as a copy of the
[SimplePod](https://github.com/cbrake/simplepod) Zola theme by Cliff Brake,
folded directly into this repo and modified: `templates/base.html`,
`templates/robots.txt` and `static/style.css` come from it, and
`templates/index.html` and `templates/page.html` grew out of its versions.
SimplePod is distributed under the MIT License:

> MIT License
>
> Copyright (c) 2026 Cliff Brake
>
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.

[Pico CSS](https://picocss.com) (`static/pico.min.css`) is MIT-licensed; its
copyright notice is kept in the file's header.
