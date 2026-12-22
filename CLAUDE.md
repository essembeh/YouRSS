# YouRSS

## Philosophy

YouRSS is an alternative front-end to YouTube built on the **RSS feeds** YouTube publishes for
every channel and playlist. RSS is an open and stable way to share content: it lets people choose
how, and with which application, they follow what they like. YouRSS is a small RSS client for the
browser, nothing more.

What it gives: the latest videos of the channels you chose, on one page. No account, no
registration, no ads, no recommendations, no tracking.

Principles, in order of importance when they conflict:

1. **RSS first.** What a feed provides is read from the feed. Feeds are fetched live, unless the
   disk cache holds a copy younger than a few minutes.
2. **Pass through, never proxy.** The browser loads thumbnails, avatars and the player straight
   from YouTube, and every link (RSS feed, channel page) points to YouTube. The server never
   relays media.
3. **Stateless server.** No database, no session. One cookie only: the signed login of a user
   behind a password, checked without any server state (`docs/specs/login.md`). What belongs to a
   visitor (folders, theme, density, watched videos) lives in the browser, in `localStorage`.
4. **Cache as little as possible.** No cache by default. One server cache, on disk, can be turned
   on: the feeds for a few minutes (and up to two days when YouTube fails) and the channel names
   and avatars for a week. Nothing else, and never media.
5. **Stay light.** One small FastAPI application, server-rendered templates, htmx for the dynamic
   parts, vanilla CSS and JavaScript. No front-end framework, no build step.
6. **Three kinds of pages, told apart by who holds them** (`docs/specs/landing-page.md`). A *local* page (`/`) is
   built by the visitor, folders of channels kept in `localStorage`. A *portable* page (`/#page=<name>;…`, exported
   as a link or a QR code) is held by its address only, editing it makes another address. A *hosted* page
   (`/u/<user>`) is configured by the administrator, read only. What is shown has an address, the same way on all:
   the path or the fragment is the page, `?f=<folder>` its folder, `&c=<id>` a channel opened inside it.
   The viewer (`/watch?v=<id or link>`, `docs/specs/video-viewer.md`) is none of them: one video, no sidebar, its channel
   opened in a portable page of its own or added to the local page.

Not goals: accounts, comments, searching videos, recommendations, downloads, relaying or storing
media.

## Stack

Python 3.13, FastAPI, Jinja2, Pydantic (settings, models, `pydantic-xml` for the feeds),
`rapid-api-client` for every HTTP call (one shared httpx client over HTTP/2), loguru. Front: htmx served
by the instance, one CSS file, vanilla JavaScript modules (ES modules resolved by an import map, no build step).

## Layout

| Path | Content |
| --- | --- |
| `src/yourss/main.py` | the FastAPI application |
| `src/yourss/schema.py`, `settings.py` | settings (`YOURSS_*`) and the pages and users file model |
| `src/yourss/warmup.py` | the background refresh of every page, started by the `lifespan` of the application |
| `src/yourss/routers/` | pages (`web`), htmx fragments (`htmx`), `api`, the former addresses (`legacy`) |
| `src/yourss/youtube/` | HTTP client, RSS feed models, video and channel models |
| `src/yourss/templates/`, `static/` | Jinja templates, `yourss.css`, the `yourss*.js` modules, `htmx-<version>.min.js` (bumped by hand), icons |
| `charts/yourss/` | Helm chart, one value per setting, same defaults as the application |
| `samples/users.yaml` | example of a pages and users file, also used by the development `.env` |
| `tests/` | pytest suite, its RSS fixtures are in `tests/data/` |

## Commands

The `Justfile` is the interface of the project:

- `just check`: `check-python` (ruff format, ruff check, mypy strict on `src` and `tests`) then `check-web` (oxlint on the
  JavaScript, djlint on the templates). uv only holds the Python tooling: the other tools come from `shell.nix`, whose
  nixpkgs is pinned by revision and sha256, the same in the CI
- `just test`: pytest with coverage, offline: Youtube is a fake transport replaying the answers recorded
  under `tests/data/youtube/` (`docs/specs/youtube-fake.md`)
- `just test-live`: the same suite against the real Youtube; `just test-record`: refresh the recorded answers
- `just webapp`: development server on http://localhost:8000
- `just format`, `just audit`, `just update-dependencies`, `just release`, `just publish`

`just check` and `just test` must both pass before a change is considered done.

## Vendored libraries

JavaScript libraries are committed as published, never edited, and bumped by hand: neither `just audit` nor
`just update-dependencies` sees them. Check their releases when the dependencies are updated. Each is listed in the
README ("Bundled libraries") with its version and license.

- **htmx**: `static/htmx-<version>.min.js`, one file, named in `base.jinja-html`.
- **qr** (https://github.com/paulmillr/qr, npm `qr`, MIT or Apache-2.0): `static/qr-<version>/` holds `index.js` (makes),
  `decode.js` (reads, imports `./index.js`, hence the folder) and `LICENSE-MIT`. Still 0.x: read its changelog.

To update `qr`:

1. `npm view qr version` or https://registry.npmjs.org/qr/latest; wait two weeks after a release.
2. Download `https://registry.npmjs.org/qr/-/qr-<version>.tgz` out of the repository, check its sha512 against
   `dist.integrity`, its `src/` against the GitHub tag, and read the diff with the files in place: no network, storage,
   `eval` nor dynamic import.
3. Copy the three files unchanged in `static/qr-<version>/`, remove the former folder.
4. Change the version in `base.jinja-html` (import map), `tests/test_web.py` (`QR_LIBRARY` and its sha256), the README and
   the options used in `yourss-share.js` if the API moved: `encodeQR(text, "raw", {ecc, border})` and
   `decodeQR(image, {effort, timeLimit})`.
5. `just check`, `just test`, then in a browser: export, save the image of the QR code, import it. `ecc: "low"` must keep 2953 bytes.

## Conventions

- Python follows the `seb-python` skill: `uv` for everything, ruff at 120 columns, mypy strict,
  comments of one or two lines, code and documentation in English.
- A setting is a `YOURSS_*` variable declared in `AppSettings`, documented in the README table and
  mirrored by a Helm value with the same default.
- Front-end: every command is a `[data-action]` element handled in `yourss.js` (the entry module,
  its imports are the other `yourss-*.js`, listed in its header and in `base.jinja-html`), CSS classes are
  prefixed `yourss-`, themes are sets of CSS variables selected by `<html data-theme>`. Anything
  a visitor can tune is a browser setting, not a server one. The only inline script, in the head of
  `base.jinja-html`, applies what must act before first paint: the theme, the Frame thumbnails
  swapped before the lazy images load, and the cleaned titles.
- Front-end state lives in the URL (what is shown, bookmarkable) and in `localStorage` (what belongs to the
  visitor); `sessionStorage` only holds what lasts as long as the tab (the edited addresses, the bookmark notice). Everything else is read from the DOM when needed,
  never mirrored in a script variable that has to be kept in sync. A copy made for a reason (the
  feed kept for the counters) carries what it was taken from and is rebuilt from the page.
- Design notes live in `docs/specs/`, which is ignored by git in this repository.
- Commits use a gitmoji and go to `main`. Commit or push only when asked.
- While developing, quick checks only: the full tests, the browser scenarios and the screenshots wait until the development
  is done. When asked to commit, first run them, then check that the screenshots (`images/`) and the documentation (README,
  chart README, `CLAUDE.md`, specs) match what the application now does, and update what does not.
