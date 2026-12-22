/**
 * YouRSS front-end behaviours (see docs/specs/ui-redesign.md).
 *
 * DOM conventions used by the templates:
 *  - a video is `.yourss-video#yourss-video-<id>` with `data-video-id` and optional `data-channel-id`;
 *    its media box is `.yourss-media` (thumbnail `img.yourss-thumbnail`; the player chrome is cloned in while it plays)
 *  - every command is a `[data-action]` element handled by the `actions` table below
 *  - a channel avatar is `img.yourss-avatar` (retried when it fails to load)
 *  - `template#yourss-empty-template` holds the empty state of a tab, `template#yourss-failed-template` the
 *    failure state shown when a channel or tab request fails
 *  - dialogs: `#yourss-settings`, `#yourss-shortcuts`, `#yourss-ask`, and those of the page of a visitor
 *  - the page of a visitor (`<body data-own-page>`) is kept in localStorage by yourss-page.js; channels are added with a
 *    `form.yourss-add-form` (docs/specs/landing-page.md)
 *
 * State classes: `is-playing`, `is-docked`, `is-watched`, `is-focused`, `is-filtered`,
 * `is-portrait` on a video; `listening`, `menu-open`, `hide-watched`, `no-watched`, `watched-ready`, `listen-cover`,
 * `density-*` on body; `clean-titles` on html. Elements of the watched feature carry `data-watched-feature`.
 *
 * Everything is client side: theme, density, switches and watched videos live in localStorage
 * (`yourss-*` keys) and never reach the server; sessionStorage holds what only lasts as long as the tab.
 *
 * ES modules without a build step, resolved by the import map of the base template:
 * `yourss/core` (helpers, storage, questions), `yourss/watched` (watched videos, counters), `yourss/player`
 * (YouTube player), `yourss/listen` (listen mode), `yourss/folders` and `yourss/swipe` (moving inside a page), the page of a
 * visitor in `yourss/page` (model), `yourss/share` (export, import), `yourss/editor` (interface) and `yourss/add` (add form), its tour in `yourss/tour`,
 * the viewer of a video in `yourss/viewer`, and this entry point
 * (settings, keyboard, commands, htmx hooks).
 */
import { $, $$, ask, flag, focusVideo, focusedVideo, listening, on, session, store, videoOf, visibleVideos } from "yourss/core"
import { applyWatched, captureFeed, feedIds, setWatched } from "yourss/watched"
import { folderEls, folderLoaded, markActiveChannel, moveChannel, showFolder, stepFolder, syncChannelFromUrl, syncFolderFromUrl, unfold } from "yourss/folders"
import { enterListen, listenInUrl, listenNav, listenNavGo, listenNavUnfold, listenRefresh, withListen } from "yourss/listen"
import { initOwnPage, editorActions } from "yourss/editor"
import { addActions, openAddDialog } from "yourss/add"
import { PAGE_KEYS, readPage, sizeText } from "yourss/page"
import { initTour, tourActions } from "yourss/tour"
import { initViewer, viewerActions } from "yourss/viewer"
import "yourss/swipe"
import {
  closePlayer,
  dismissPlayer,
  leaveCard,
  placeStage,
  play,
  refreshTitles,
  seekBy,
  step,
  togglePlayback,
  undock,
} from "yourss/player"

/* ---------- settings: theme, density and on/off flags ---------- */
const THEMES = ["neon", "dark", "light"]
const DENSITIES = ["compact", "normal", "large"]
const THUMBNAILS = ["cover", "frame"]
const pick = (key, choices, fallback) => (choices.includes(store.get(key)) ? store.get(key) : fallback)

function setPressed(el, pressed) {
  el.classList.toggle("active", pressed)
  el.setAttribute("aria-pressed", String(pressed))
}

// Apply the stored settings to the page and mirror them in the settings dialog.
function applySettings() {
  const theme = pick("theme", THEMES, document.documentElement.dataset.theme)
  const density = pick("density", DENSITIES, "normal")
  document.documentElement.dataset.theme = theme
  DENSITIES.forEach((d) => document.body.classList.toggle(`density-${d}`, d === density))
  // The cover or a frame of the video: the swap itself is done by the head script of the page (base template)
  const thumbnail = pick("thumbnail", THUMBNAILS, "cover")
  document.documentElement.dataset.thumbnail = thumbnail
  window.yourssThumbnails?.(document)
  // Clean titles: rewritten by the head script too, then copied again to the player
  const root = document.documentElement
  if (root.classList.contains("clean-titles") !== flag("clean-titles")) {
    root.classList.toggle("clean-titles", flag("clean-titles"))
    window.yourssTitles?.()
    refreshTitles()
  }
  document.body.classList.toggle("listen-cover", flag("listen-cover"))
  document.body.classList.toggle("no-watched", !flag("new-videos"))
  document.body.classList.toggle("hide-watched", flag("new-videos") && flag("hide-watched"))
  // Mini player turned off while in use: its card is out of the screen, so the player is closed
  if (!flag("dock") && $(".yourss-video.is-docked")) {
    closePlayer()
  }
  // The browser chrome follows the theme (top bar colour)
  const chrome = getComputedStyle(document.documentElement).getPropertyValue("--bg-side").trim()
  $('meta[name="theme-color"]')?.setAttribute("content", chrome)
  $$('[data-action="set-theme"]').forEach((el) => setPressed(el, el.dataset.value === theme))
  $$('[data-action="set-density"]').forEach((el) => setPressed(el, el.dataset.value === density))
  $$('[data-action="set-thumbnail"]').forEach((el) => setPressed(el, el.dataset.value === thumbnail))
  $$('[data-action="toggle"]').forEach((el) => el.setAttribute("aria-pressed", String(flag(el.dataset.flag))))
  $$('[data-action="set-flag"]').forEach((el) => setPressed(el, flag(el.dataset.flag) === (el.dataset.value === "1")))
}

function setSetting(key, value) {
  store.set(key, value)
  applySettings()
}

/* ---------- search: filters the cards of the page by title and channel name ---------- */
function applySearch() {
  const query = ($("#yourss-search")?.value || "").trim().toLowerCase()
  const clear = $(".yourss-search-clear")
  if (clear) {
    clear.hidden = query === ""
  }
  $$(".yourss-video, .yourss-card").forEach((el) => {
    el.classList.toggle("is-filtered", query !== "" && !el.textContent.toLowerCase().includes(query))
  })
}

/* ---------- keyboard navigation in the grid ---------- */
// Move the selection in the grid: left / right follow the reading order, up / down go to the
// card of the row above / below which is the closest horizontally.
function moveFocus(direction) {
  const videos = visibleVideos()
  const current = focusedVideo() || $(".yourss-video.is-playing")
  const index = videos.indexOf(current)
  if (index < 0) {
    // Nothing selected yet: start from the first card on screen
    focusVideo(videos.find((el) => el.getBoundingClientRect().bottom > 0) || videos[0])
  } else if (direction === "left" || direction === "right") {
    focusVideo(videos[index + (direction === "right" ? 1 : -1)] || current)
  } else {
    focusVideo(cardInNextRow(videos, current, direction === "down") || current)
  }
}

const center = (box) => box.left + box.width / 2

function cardInNextRow(videos, current, down) {
  const box = current.getBoundingClientRect()
  const beyond = videos
    .map((el) => ({ el, box: el.getBoundingClientRect() }))
    .filter((item) => (down ? item.box.top >= box.bottom - 1 : item.box.bottom <= box.top + 1))
  if (beyond.length === 0) {
    return null
  }
  const tops = beyond.map((item) => item.box.top)
  const rowTop = down ? Math.min(...tops) : Math.max(...tops)
  const row = beyond.filter((item) => Math.abs(item.box.top - rowTop) < 2)
  row.sort((x, y) => Math.abs(center(x.box) - center(box)) - Math.abs(center(y.box) - center(box)))
  return row[0].el
}

/* ---------- images ---------- */
// Portrait thumbnails (shorts) are flagged so that CSS can switch the aspect ratio.
function flagPortrait(img) {
  if (img.naturalHeight > img.naturalWidth) {
    img.closest(".yourss-media")?.classList.add("is-portrait")
  }
}

function watchThumbnails() {
  $$("img.yourss-thumbnail").forEach((img) => {
    if (img.complete) {
      flagPortrait(img)
    } else {
      img.addEventListener("load", () => flagPortrait(img), { once: true })
    }
  })
}

// Google rate limits the avatars (HTTP 429): a failed one is retried a few times.
const AVATAR_RETRY_DELAYS = [2000, 6000, 15000]

function retryAvatar(event) {
  const img = event.target
  if (!(img instanceof HTMLImageElement) || !img.classList.contains("yourss-avatar")) {
    return
  }
  const attempt = Number(img.dataset.retry || 0)
  if (attempt < AVATAR_RETRY_DELAYS.length) {
    img.dataset.retry = attempt + 1
    const src = img.getAttribute("src")
    setTimeout(() => img.isConnected && (img.src = src), AVATAR_RETRY_DELAYS[attempt])
  }
}

/* ---------- commands: one entry per `data-action` value ---------- */
const actions = {
  play: (el) => play(videoOf(el).dataset.videoId),
  "folder-step": (el) => stepFolder(Number(el.dataset.step)),
  "close-player": dismissPlayer,
  undock,
  listen: () => (listening() ? closePlayer() : enterListen()),
  "listen-nav": () => listenNav(),
  "listen-go": listenNavGo,
  "listen-unfold": listenNavUnfold,
  step: (el) => step(Number(el.dataset.step)),
  seek: (el) => seekBy(Number(el.dataset.seconds)),
  "toggle-playback": togglePlayback,
  "toggle-watched": (el) => {
    const video = videoOf(el)
    setWatched([video.dataset.videoId], !video.classList.contains("is-watched"))
  },
  // The share sheet of the system where the browser has one (HTTPS only), else the mail link
  share: (el, event) => {
    if (navigator.share) {
      event.preventDefault()
      navigator.share({ title: el.dataset.title, url: el.dataset.url }).catch(() => undefined)
    }
  },
  "mark-feed-watched": () => setWatched(feedIds()),
  // The videos listed on the channel page, plus the ones the feed knows for this channel.
  "mark-channel-watched": (el) => {
    const onPage = $$("#tab-content .yourss-video[data-video-id]").map((video) => video.dataset.videoId)
    setWatched([...onPage, ...feedIds(el.dataset.channelId)])
    el.classList.add("is-done")
  },
  tab: (el) => $$(".yourss-tab", el.closest('[role="tablist"]')).forEach((tab) => setPressed(tab, tab === el)),
  menu: () => document.body.classList.toggle("menu-open"),
  settings: () => $("#yourss-settings").showModal(),
  shortcuts: () => $("#yourss-shortcuts").showModal(),
  "close-dialog": (el) => el.closest("dialog").close(),
  "set-theme": (el) => setSetting("theme", el.dataset.value),
  "set-density": (el) => setSetting("density", el.dataset.value),
  "set-thumbnail": (el) => setSetting("thumbnail", el.dataset.value),
  toggle: (el) => setSetting(el.dataset.flag, flag(el.dataset.flag) ? "0" : "1"),
  "set-flag": (el) => setSetting(el.dataset.flag, el.dataset.value),
  "reset-storage": async () => {
    if (await ask("Reset", "Reset every setting and forget the watched videos? Your folders are kept.", "Reset")) {
      store.clear(PAGE_KEYS)
      location.reload()
    }
  },
  "reset-all": async () => {
    const page = readPage()
    const what = `your local page ${page.name} (${sizeText(page)}), the settings and the watched videos`
    if (await ask("Reset all", `Delete ${what} from this browser? To keep a copy of the page, export it first from its menu.`, "Delete all")) {
      store.clear()
      session.wipe()
      // Without the query and the fragment: the page of the address would be shown instead of the blank one
      location.replace(location.pathname)
    }
  },
  dismiss: (el) => el.parentElement.remove(),
  "clear-search": () => {
    $("#yourss-search").value = ""
    applySearch()
    $("#yourss-search").focus()
  },
  "scroll-top": () => window.scrollTo({ top: 0, behavior: "smooth" }),
  ...editorActions,
  ...addActions,
  ...tourActions,
  ...viewerActions,
}

on("click", (event) => {
  // A click on the backdrop lands on the dialog element itself.
  if (event.target instanceof HTMLDialogElement) {
    event.target.close()
    return
  }
  // The row of a folder is its Home (htmx loads it), only its caret folds it: never the native toggle
  const summary = event.target.closest("details.yourss-folder > summary")
  if (summary) {
    event.preventDefault()
    const details = summary.parentElement
    if (event.target.closest(".yourss-caret")) {
      // Unfolding a folder never loaded in this page is opening it: its entries come with its Home
      if (details.open) {
        details.open = false
      } else if (folderLoaded(details.dataset.folder)) {
        unfold(details)
      } else {
        showFolder(details.dataset.folder, { push: true })
      }
      return
    }
    if (!event.target.closest("[data-action]")) {
      unfold(details)
      // Choosing a folder leaves the drawer (phones) like choosing a channel does; the caret (a synthetic click) keeps it
      if (event.isTrusted) {
        document.body.classList.remove("menu-open")
      }
      return
    }
  }
  const trigger = event.target.closest("[data-action]")
  if (trigger) {
    actions[trigger.dataset.action]?.(trigger, event)
  }
  // A click on a card, outside its image and its commands, selects it without playing
  const card = videoOf(event.target)
  if (card && !event.target.closest("[data-action], a, button")) {
    focusVideo(card, false)
  }
  // Leaving the drawer by a link or by the settings entry closes it (phones).
  if (event.target.closest('.yourss-sidebar a, .yourss-sidebar [data-action="settings"]')) {
    document.body.classList.remove("menu-open")
  }
})

// A click with a modifier is the browser's (new tab, new window): htmx would load the link in the page
on("click", (event) => {
  if ((event.ctrlKey || event.metaKey || event.shiftKey) && event.target.closest("a[hx-get]")) {
    event.stopPropagation()
  }
}, { capture: true })

on("input", (event) => {
  if (event.target.id === "yourss-search") {
    applySearch()
  }
})

on("keydown", (event) => {
  const typing = event.target.matches("input, textarea, [contenteditable]")
  if (event.key === "Escape") {
    document.body.classList.remove("menu-open")
    if (listenNav(false)) {
      return
    }
    if (typing) {
      event.target.value = ""
      event.target.blur()
      applySearch()
    } else if (!$("dialog[open]") && !document.fullscreenElement) {
      dismissPlayer()
    }
    return
  }
  if (typing || event.ctrlKey || event.metaKey || event.altKey) {
    return
  }
  // No other page shortcut while a dialog or a menu is open.
  if ($("dialog[open], .yourss-account-menu:not([hidden])")) {
    return
  }
  const video = focusedVideo()
  const shift = event.shiftKey
  const folders = folderEls().length > 0
  const shortcuts = {
    "/": () => $("#yourss-search")?.focus(),
    "?": () => $("#yourss-shortcuts").showModal(),
    // In listen mode, Shift + left / right go back / forward 30 seconds in the mini player
    // Otherwise, on a user, Shift + left / right open the previous / next folder
    ArrowRight: () => (shift && listening() ? seekBy(30) : shift && folders ? stepFolder(1) : moveFocus("right")),
    ArrowLeft: () => (shift && listening() ? seekBy(-30) : shift && folders ? stepFolder(-1) : moveFocus("left")),
    // With Shift, up / down walk the sidebar (Home, then each channel) instead of the grid
    ArrowDown: () => (shift ? moveChannel(1) : moveFocus("down")),
    ArrowUp: () => (shift ? moveChannel(-1) : moveFocus("up")),
    n: () => step(1),
    p: () => step(-1),
    // Space plays the selected card (in listen mode: play / pause); without a selection, it scrolls the page
    " ": () => (listening() ? togglePlayback() : video ? play(video.dataset.videoId) : false),
    l: () => (listening() ? closePlayer() : enterListen()),
    w: () => video && setWatched([video.dataset.videoId], !video.classList.contains("is-watched")),
    h: () => flag("new-videos") && setSetting("hide-watched", flag("hide-watched") ? "0" : "1"),
    a: openAddDialog,
    x: dismissPlayer,
  }
  if (event.key in shortcuts && shortcuts[event.key]() !== false) {
    event.preventDefault()
  }
})

/* ---------- htmx: content swaps (channel page, tabs, infinite scroll, history) ---------- */
// Everything that depends on the cards currently in the page.
function refresh() {
  watchThumbnails()
  applyWatched()
  applySearch()
  listenRefresh()
  placeStage()
}

// htmx sends the whole address with each request: a fragment holds the folders, it stays in the browser
on("htmx:configRequest", (event) => {
  event.detail.headers["HX-Current-URL"] = location.href.split("#")[0]
})
on("htmx:afterSettle", refresh)
on("htmx:pushedIntoHistory", () => {
  // The notice is about the page as it was opened
  $("#yourss-bookmark-notice")?.setAttribute("hidden", "")
  markActiveChannel()
  // The links of the page do not carry the mode: the address keeps it while it lasts
  if (listening()) {
    history.replaceState(history.state, "", withListen(location.href))
  }
})
on("htmx:historyRestore", () => {
  closePlayer()
  captureFeed()
  syncFolderFromUrl()
  syncChannelFromUrl()
  refresh()
})

// New content closes the player, appending (infinite scroll) must not; in listen mode the new cards become the queue.
on("htmx:beforeSwap", (event) => {
  const swap = event.detail.elt.getAttribute("hx-swap") || "innerHTML"
  if (!swap.startsWith("afterend") && !swap.startsWith("beforeend")) {
    if (listening()) {
      leaveCard()
    } else {
      closePlayer()
    }
  }
})

// A failed channel or tab request must not leave the previous content on screen: show the failure state.
function showFailure(event) {
  const target = event.detail.target
  if (target?.id === "tab-content" || target?.id === "yourss-content") {
    closePlayer()
    target.replaceChildren($("#yourss-failed-template").content.cloneNode(true))
  }
}
on("htmx:responseError", showFailure)
on("htmx:sendError", showFailure)

/* ---------- boot: a module runs once the document is parsed ---------- */
document.addEventListener("error", retryAvatar, true)
window.addEventListener("scroll", () => $("#scroll-to-top").classList.toggle("visible", window.scrollY > 300), {
  passive: true,
})
applySettings()
initOwnPage()
initTour()
captureFeed()
syncFolderFromUrl()
syncChannelFromUrl()
refresh()
if (listenInUrl()) {
  enterListen()
}
initViewer()

// Handy from the browser console and from tests.
window.yourss = { play, closePlayer, enterListen, setSetting, setWatched, store }
