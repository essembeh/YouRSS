![Github](https://img.shields.io/github/tag/essembeh/yourss.svg)

# YouRSS

> A minimal Youtube RSS feed viewer for your browser: the latest videos of the channels you chose, on one page. No account, no registration, no ads, no recommendations, no tracking.

![YouRSS on desktop and on mobile: a folder and its latest videos (neon theme)](./images/yourss_hero.png)

<details>
<summary>More screenshots</summary>

| The home page, on a first visit | The player takes the whole row |
| --- | --- |
| ![Home page](./images/yourss_home.png) | ![Player](./images/yourss_player.png) |
| **A channel, opened inside its folder** | **The menu of your page** |
| ![Channel view](./images/yourss_channel.png) | ![Menu](./images/yourss_menu.png) |
| **Export: an address, a QR code or a file** | **The folders of a hosted page, added to yours** |
| ![Export](./images/yourss_export.png) | ![Add to my page](./images/yourss_user.png) |
| **A portable page and its menu** | **A new portable page** |
| ![Portable page](./images/yourss_portable.png) | ![New portable page](./images/yourss_new_portable.png) |

<p align="center">
  <img src="./images/yourss_mobile_menu.png" alt="YouRSS on mobile: the folders and their channels" width="30%">
  <img src="./images/yourss_mobile_export.png" alt="YouRSS on mobile: the QR code of the page" width="30%">
  <img src="./images/yourss_mobile_settings.png" alt="YouRSS on mobile: the settings" width="30%">
</p>

</details>

## 🚀 Try the demo

**https://yourss.onrender.com**

> This demo is a public instance, shared by everyone and hosted on a free plan: it sleeps when nobody uses it, so the first page may take about a minute to show up. It comes without any guarantee and can be limited or stopped at any time: to follow your channels every day, [install your own](#-install).

## ✨ Features

### 🗂️ Three kinds of pages

| | Address | Where it lives | Who changes it |
| --- | --- | --- | --- |
| 🏠 **Local page** | `/` | your browser | you |
| 🔗 **Portable page** | `/#page=…` | its address: a bookmark, a link, a QR code | you, each change makes another address |
| 🗄️ **Hosted page** | `/u/<user>` | the instance | its administrator |

The icon and the color at the top of the sidebar tell them apart. The settings and the watched videos are those of your browser, whatever the page.

### 🧱 Build your local page

No account: your page is kept by your browser.

- the home page is your *local* page: it starts with a *Homepage* folder, add your first channel there, start from the demo or import a page
- a short tour then points at what the page is edited with; *Show me around*, in the menu of the page, plays it again
- sort your channels and playlists into folders: create, rename, move and delete them from the sidebar
- a channel is added by its handle (`@name`), its *channel_id*, its address or the address of one of its videos; a playlist by its id or its address. Several at once, separated by commas or spaces

A click on its name, at the top of the sidebar, opens the menu of the page: rename, export and import it, start a new portable page, the settings and the tour.

### 💾 Save it, take it elsewhere

Your page only lives in your browser: *Export* is its backup, and the way to another device.

| | To share | To keep |
| --- | --- | --- |
| **Address** | a page of its own, to open anywhere | drag it to the bookmarks bar, or add it to the home screen of a phone |
| **QR code** | scan it with another phone | save its image (long press or right click), handy in the gallery of a phone |
| **JSON file** | send it | the only one without a size limit: a big page does not fit in a QR code |

- *Import a file* takes the JSON file or the image of the QR code, and replaces your folders after asking. Your settings and the videos you watched stay
- *Rename*, in the menu, names the page: its bookmark takes this name
- opening an *Address* shows a *portable* page, without changing your local one: bookmark as many as you want. Its menu adds it to your local page, or replaces it
- *New portable page*, in the menu of any page, starts an empty one. Nothing of it is saved by your browser: bookmark it, or use *Add to my page*
- editing a portable page makes another address, going back undoes it: export it again to keep the change
- each of them is a copy of your page at that moment: export it again after a change, a dot on the menu reminds you
- the image of a QR code is read by your browser, and your folders are never sent with the address

### 👥 Hosted pages

The administrator of an instance can declare *users*, whose *pages* are named lists of channels and playlists, behind a password or not. They look like your own page, at `/u/<user>`, and follow the changes of the administrator.

*Add to my page*, in their menu, copies their folders to yours: nothing of yours is removed, a folder of the same name gets what it misses. The copy is then yours to edit, and no longer follows the original.

### 📰 One page for all your subscriptions

A page shows the last 15 videos of each channel and what the feed of each playlist holds, sorted by date.

Turn on *Remember watched* in the settings and the videos you played for a few seconds are marked as watched: on the next visit a `NEW` marker and a counter per channel show what you have not seen yet, and an *All / New* switch hides the rest. This is stored in your browser only.

### 🎧 Listen to a page, in the car or while you work

<p align="center">
  <img src="./images/yourss_mobile_listen.png" alt="The listen mode on a phone: the whole screen, finger sized commands" height="420">
  <img src="./images/yourss_listen.png" alt="The listen mode on desktop: a mini player over the page" height="420">
</p>

*Listen* plays the videos of the page one after the other, as a playlist of music.

- **on a phone** it takes the whole screen, with finger sized commands for a phone on a car mount: previous, play / pause, next, −30 / +30 seconds (hold them to jump further, a bubble shows how far), the channel and the title, the next one. The screen stays on while it plays (an embedded Youtube player stops when the screen locks), and a button shows the thumbnail instead of the video
- **on desktop** it is a mini player in a corner, the page stays below: a click on a video plays it there
- start it with the headphones button, the `l` key or 🎧 in the mini player, or add `?listen` to the address of a page: bookmark it, or add it to the home screen of your phone
- *Listen* at the top of the player chooses what to listen to: the whole page, or a channel of the page and one of its tabs (Recent, Videos, Shorts, Streams). Opening another folder or channel keeps listening: its videos become the playlist
- ✕ or `Esc` stops it

### ▶️ Play in the page

Click a thumbnail to play: the player takes the whole row, or the whole screen on a phone. A link on each card opens the video on Youtube, another shares it, by the share menu of the phone or by mail. To play the videos one after the other, use *Listen*.

### 📺 Keep watching while you browse

With the *Mini player*, on by default in the settings: when you scroll away, the video keeps playing in a corner of the screen, without a gap, while you browse the rest of the page. Its card shows where it comes from, a click (or ↩) brings you back to it and 🎧 turns it into the listen player. Turned off, the player is closed as soon as its card leaves the screen. Opening another folder or channel closes it.

### 🔗 Open a video someone sent you

Paste the link of a Youtube video after `/watch?v=` and it plays in *YouRSS*, alone on its page, with its title and its channel. Under it, *Browse* opens the channel in a new tab, in a portable page holding only that channel, and *Add to my page* puts it in one of your folders.

Links to shorts and lives work too. A bookmarklet, a keyword in Firefox or a shortcut of the share menu on iPhone make it one click: see [Open Youtube links in YouRSS](#-open-youtube-links-in-yourss).

### 📂 Channels and playlists, inside the page

Click a channel in the sidebar to browse it without leaving your page: its recent videos, all its videos, its shorts, its streams and its playlists. A playlist opens the same way, with two tabs: Recent, what its feed holds, and All, every video of the list in its order; a playlist picked in a channel opens on All, under the header of the channel, with a button back to its playlists.

### 🎁 And also

- three themes (neon, dark, light), to pick on the home page or in the settings, and three density levels
- thumbnails: the cover chosen by the channel, or a frame from the middle of the video, less clickbait
- *Clean titles* in the settings: no more UPPERCASE TITLES
- *No captions* in the settings: Youtube turns captions on by itself (a video in another language than your browser), this setting, on by default, starts every video without them
- works on desktop and mobile, can be added to the home screen of a phone
- instant search in the titles
- keyboard shortcuts: arrows move in the grid, `Space` plays, `n`/`p` play the next/previous video, `l` listens, `Shift`+`↑`/`↓` change channel, `Shift`+`←`/`→` change folder… press `?` for the list
- light: server-rendered pages, [htmx](https://htmx.org/), one CSS file and a few JavaScript modules, no framework, no build step

## 💡 Philosophy

Youtube publishes an RSS feed for every channel. RSS is an open and stable way to share content, it has been for decades: it lets *you* choose how, and with which application, you follow what you like.

*YouRSS* is a small RSS client for the browser, nothing more:

- **no account**: the channels you follow stay in your browser, you share them when you want to
- **nothing but the content you chose**: no ads, no suggested videos
- **nothing kept on the server**: no database, no session, and no cookie but the login of a *user* behind a password; your settings and the videos you watched stay in your browser
- **straight from Youtube**: thumbnails, avatars and the player are loaded by your browser, the server never relays them

# 📦 Install

## 🐍 From the source

First, you need [uv](https://docs.astral.sh/uv/), see [installation documentation](https://docs.astral.sh/uv/getting-started/installation/):

```sh
$ git clone https://github.com/essembeh/YouRSS
$ cd YouRSS
$ uv sync
$ uv run --env-file .env -- fastapi dev src/yourss/main.py

# or if you use just
$ just run
```

Then visit [http://localhost:8000/](http://localhost:8000/)

## 🐳 From docker

Using Docker you can run the latest image build on the latest commit:

```sh
$ docker run -d --name yourss -p 8000:8000 ghcr.io/essembeh/yourss:main
```

Then visit [http://localhost:8000/](http://localhost:8000/)

## ☸️ Install Helm Chart for Kubernetes

You need an access to a Kubernetes cluster and `helm` tool installed.
```sh
# add the helm repository
$ helm repo add yourss https://essembeh.github.io/YouRSS/ 
# get the values.yaml
$ helm show values yourss/yourss > myvalues.yaml
# edit the values for your needs
$ vim myvalues.yaml
# install release
$ helm install my-yourss yourss/yourss -f myvalues.yaml
```

> Note: you need to add an *Ingress* to access the *Service* from outside your cluster.

You can then forward the service to test it:

```sh
$ kubectl port-forward service/my-yourss 8000:http
```

Then visit [http://localhost:8000/](http://localhost:8000/)

# ⚙️ Configuration

*YouRSS* can be configured using environment variables.

| VARIABLE | DEFAULT | HELM VALUE | DESCRIPTION |
|----------|---------|------------|-------------|
| YOURSS_HOSTED_ONLY | `False` | `yourss.hostedOnly` | By default, visitors can build their own pages: *local*, kept in their browser, or *portable*, kept in an address. If set to `true`, the instance only has the *hosted* pages, those of its *users*, and the home page shows an error (`403`) |
| YOURSS_MAX_FOLDER_ITEMS | `20` | `yourss.maxFolderItems` | How many channels and playlists a folder of a local or portable page may hold. The hosted pages are not limited |
| YOURSS_SHARE_ENABLED | `True` | `yourss.shareEnabled` | Each video card has a link to share the video, by the share menu of the system or else by mail. If set to `false`, the link is hidden |
| YOURSS_API_DOCS_ENABLED | `False` | `yourss.apiDocsEnabled` | If set to `true`, the generated API documentation is served at `/docs`, `/redoc` and `/openapi.json`. Meant for development: it is off in the docker image and in the Helm chart |
| YOURSS_USERS_FILE |  | `yourss.users` | The users of the instance and their pages, in a YAML file (the Helm chart builds it from the values and stores it in a *Secret*) |
| YOURSS_CACHE_ENABLED | `False` | `yourss.cacheEnabled` | Keep the RSS feeds and the channel metadata (name, avatar) on disk. A feed younger than `YOURSS_CACHE_RSS_TTL` is served without asking Youtube, and when the fetch fails (Youtube's daily transient `404` windows, errors, timeouts) a feed younger than `YOURSS_CACHE_RSS_FALLBACK_TTL` is served instead of the error. Off by default: nothing is cached, every page load fetches its feeds and scrapes a page per channel |
| YOURSS_CACHE_FOLDER |  | `yourss.cacheFolder` | Where the cache lives (created at startup, the application refuses to start if it cannot write there). If unset, a temporary folder `yourss-*` is created at startup |
| YOURSS_CACHE_RSS_TTL | `PT30M` | `yourss.cacheRssTtl` | How long a cached feed is served without asking Youtube (ISO-8601 duration, e.g. `PT30M`, or a number of seconds) |
| YOURSS_CACHE_RSS_FALLBACK_TTL | `PT48H` | `yourss.cacheRssFallbackTtl` | How long a cached feed may replace a failed fetch, at least `YOURSS_CACHE_RSS_TTL`. An older feed is deleted and the error is propagated |
| YOURSS_CACHE_METADATA_TTL | `P7D` | `yourss.cacheMetadataTtl` | How long the name and avatar of a channel are served without scraping its page on Youtube (ISO-8601 duration or seconds). When the scrape fails, the cached ones are served whatever their age. Browsers keep the redirect to an avatar as long |
| YOURSS_LOGIN_TTL | `P90D` | `yourss.loginTtl` | How long a browser stays logged in to a user behind a password once its form is filled (ISO-8601 duration or seconds). Behind a TLS proxy, the cookie is `Secure` only when the proxy sends `X-Forwarded-Proto` |
| YOURSS_WARMUP_ENABLED | `False` | `yourss.warmupEnabled` | With the cache on, refresh the feeds of every configured page (but those with `warmup: false`) in the background: a first round at startup, then one every `YOURSS_CACHE_RSS_TTL` minus a minute, so that a visitor always finds fresh feeds, Youtube's bad hours included (the fallback cache). It asks Youtube whether anyone visits or not. Each process refreshes its own cache: run one worker per cache |

> Note: in the users file, a channel is a *channel_id* (24 characters, like `UCa_Dlwrwv3ktrhCy91HpVRw`) or a handle (like `@JonnyGiger`), and a playlist is its id (`PL…`).

See [`.env`](./.env) for example.

## 👤 Configure users and pages

A *user* holds *pages*, named lists of channels and playlists, which become its folders:
`http://my-yourss-instance/u/alice?f=fun`. The sidebar lists the folders, one open at a time, each with its own Home;
`http://my-yourss-instance/u/alice` opens the last folder visited in this browser. A user can be protected by a *password* (plain text or argon2 hash): its pages answer a login
form, which keeps the browser logged in for `YOURSS_LOGIN_TTL` with a signed cookie (it works in a web app added to the
iOS home screen, where HTTP Basic does not), and HTTP Basic credentials (`curl -u`) are still accepted. Changing the
password logs out every browser.

To configure them:
- set `YOURSS_USERS_FILE` and point to a *YAML* file where you'll declare your *users* and their *pages*
- see [sample `users.yaml`](./samples/users.yaml) for example

```yaml
users:
  - name: alice              # letters, digits, - and _, 32 characters at most: /u/alice?f=fun, /u/alice?f=cards
    pages:
      - name: fun
        channels:
          - "@ben-j"
          - "@JonnyGiger"
      - name: cards
        warmup: false        # optional, not refreshed by the warm-up (YOURSS_WARMUP_ENABLED), true by default
        channels:
          - UCQsmxaMzYr76Yd1iqMEq8TA
```

## 🚫 Hosted pages only

By default the home page lets any visitor build a page, kept in their browser.
The administrator of an instance can turn this off, to only serve the pages of the *users* declared in the configuration:

- set `YOURSS_HOSTED_ONLY=true`, or `yourss.hostedOnly: true` in the Helm values
- the home page then shows an error (`403`), channels can no longer be added, and the address of a *portable* page is refused
- the hosted pages (`/u/<user>`) keep working, and so does `/watch`, without *Browse* nor *Add to my page*

> Note: this does not make the instance private, the routes which feed the pages (`/htmx/...`) still answer for any channel.

# 📖 Usage

| Address | What it shows |
| --- | --- |
| `http://yourss.local/` | your *local* page, on the last folder you opened |
| `http://yourss.local/?f=Homepage` | one of your folders, in this browser only: use *Export* to share your page |
| `http://yourss.local/#page=…` | a *portable* page, exported, held by its address only |
| `http://yourss.local/u/alice` | the *hosted* page of the user *alice*, on the last folder you opened |
| `http://yourss.local/u/alice?f=fun` | one of its folders |
| any of them, then `&c=UC…` or `&p=PL…` | a channel or a playlist, opened inside the folder |
| any of them, then `?listen` or `&listen` | the same, in the *Listen* mode |
| `http://yourss.local/watch?v=…` | a video, by its id or its Youtube link, with its channel to browse |

> Note: replace `yourss.local` with the URL of your *YouRSS* instance.

## 🔗 Open Youtube links in YouRSS

`http://yourss.local/watch?v=` followed by the link of a Youtube video, or its id, plays it in *YouRSS*. `http://yourss.local/watch` alone has a field to paste a link, and these steps with the address of your instance. Three ways to get there without typing it:

**A bookmarklet, on a computer.** Open the settings of *YouRSS* and drag *Open in YouRSS* to the bookmarks bar of your browser. On a Youtube video, a click on it opens the video in *YouRSS*. It holds the address of the instance it was dragged from.

**A keyword, in Firefox.** For a link someone sent you:

1. add a bookmark, *Bookmarks* › *Manage bookmarks*, then *Add bookmark* in the menu of a folder
2. URL `http://yourss.local/watch?v=%s`, keyword `yt`
3. type `yt` and the link in the address bar: Firefox puts the link in place of `%s`

**A shortcut of the share menu, on iPhone and iPad.** In the *Shortcuts* app, create a shortcut named *YouRSS*:

1. in its details, turn on *Show in Share Sheet*, and let it receive *URLs* and *Text*; *If there is no input*: *Get Clipboard*
2. add the actions *URL Encode* (the *Shortcut Input*), *URL* `http://yourss.local/watch?v=` followed by the *URL Encoded Text*, then *Open URLs*
3. in the Youtube app, Safari or Messages: *Share*, then *YouRSS* (in the Youtube app, behind *More*)

The link must be encoded: a link shared by the Youtube app carries parameters of its own (`?si=…`).

# 🛠️ Development

[uv](https://docs.astral.sh/uv/) holds the Python tooling, [Nix](https://nixos.org/download/) the rest (`shell.nix`, loaded by [direnv](https://direnv.net/) with the `.envrc`), and [just](https://just.systems/) runs the commands:

- `just run`: the application, with hot reload
- `just check`: every linter, `just check-python` (ruff, mypy) then `just check-web` (oxlint, djlint, which need Nix)
- `just test`: the test suite, without network

# 🧩 Bundled libraries

Two JavaScript libraries are served by the instance, so that nothing is loaded from a third party:

| Library | Version | License | Used for |
| --- | --- | --- | --- |
| [htmx](https://github.com/bigskysoftware/htmx) | 2.0.11 | 0BSD | the dynamic parts of the pages |
| [qr](https://github.com/paulmillr/qr), by Paul Miller | 0.7.2 | [MIT](./src/yourss/static/qr-0.7.2/LICENSE-MIT) or Apache-2.0 | making and reading the QR code of a page, only loaded for that |

# 🔗 External links

Special thanks to the amazing python frameworks: [FastAPI](https://fastapi.tiangolo.com/), [asyncio](https://docs.python.org/fr/3/library/asyncio.html), [httpx](https://www.python-httpx.org/) and [Pydantic](https://docs.pydantic.dev/) ♥️


- Youtube player API: https://developers.google.com/youtube/player_parameters
