/**
 * Moving inside a page, the one of a visitor or of a user: its folders, then the channel or playlist opened in one.
 * What is shown is named by the URL (docs/specs/landing-page.md §2).
 */
import { $, $$, on, store } from "yourss/core"
import { listenInUrl, withListen } from "yourss/listen"
import { showStart } from "yourss/editor"
import { atItsAddress } from "yourss/share"
import { captureFeed } from "yourss/watched"

/* ---------- channel or playlist opened inside a page: the URL is `<folder>&c=<channel id>` or `<folder>&p=<playlist id>` ---------- */
const SELECTION_PARAMS = { c: "channel", p: "playlist" }

function selectionFromUrl() {
  const params = new URLSearchParams(location.search)
  for (const [param, kind] of Object.entries(SELECTION_PARAMS)) {
    const id = params.get(param)
    if (id !== null && /^[\w@.-]+$/.test(id)) {
      return { kind, id }
    }
  }
  return null
}

export function markActiveChannel() {
  const wanted = selectionFromUrl()
  $$(".yourss-channel, .yourss-playlist").forEach((row) => {
    const id = row.dataset.channelId || row.dataset.playlistId
    $(".yourss-nav-item", row)?.classList.toggle("active", id === wanted?.id)
  })
  $$("details.yourss-folder > summary").forEach((el) => el.classList.toggle("active", wanted === null && el.parentElement.open))
}

// Go to the entry after (step 1) or before (step -1) the active one: Home, then each channel and playlist.
export function moveChannel(step) {
  const entries = $$("details.yourss-folder > summary, .yourss-channel .yourss-nav-item, .yourss-playlist .yourss-nav-item").filter(
    (el) => el.offsetParent !== null,
  )
  const target = entries[entries.findIndex((el) => el.classList.contains("active")) + step]
  if (target) {
    target.click()
    target.scrollIntoView({ block: "nearest" })
  }
}

// Open what the URL names when the page shows something else (fresh load, pasted URL).
// `?c=<channel>&p=<playlist>` is a playlist of the channel, opened from its Playlists tab.
export function syncChannelFromUrl() {
  const wanted = selectionFromUrl()
  const shown = $("#yourss-content [data-channel-page]")?.dataset.channelPage
  const listed = wanted && $(`.yourss-${wanted.kind}[data-${wanted.kind}-id="${CSS.escape(wanted.id)}"]`)
  const nested = wanted?.kind === "channel" ? new URLSearchParams(location.search).get("p") : null
  const shownNested = $("#yourss-content [data-channel-playlist]")?.dataset.channelPlaylist ?? null
  if (listed && (wanted.id !== shown || nested !== shownNested)) {
    const id = encodeURIComponent(wanted.id)
    const url = nested ? `/htmx/playlist/${encodeURIComponent(nested)}?tab=all&channel=${id}` : `/htmx/${wanted.kind}/${id}`
    htmx.ajax("GET", url, { target: "#yourss-content" })
  }
  markActiveChannel()
}

/* ---------- user page: a tree of pages, one open at a time, loaded on demand (docs/specs/pages-users.md) ---------- */
export const folderEls = () => $$("details.yourss-folder")
const folderEl = (name) => folderEls().find((el) => el.dataset.folder === name) || null
export const folderLoaded = (name) => ($(`ul[data-folder-list="${CSS.escape(name)}"]`)?.children.length || 0) > 0

// The path is the page (`/` or `/u/<user>`), its query what is shown in it: `?f=<folder>`, then `&c=` or `&p=`
const folderAddress = (name) => `${location.pathname}?f=${encodeURIComponent(name)}`

function folderFromUrl() {
  const name = new URLSearchParams(location.search).get("f")
  return name && folderEl(name) ? name : null
}

// The last folder shown, one per page
const lastFolderKey = () => `folder:${location.pathname}`
const rememberFolder = (name) => store.set(lastFolderKey(), name)

// One folder open at a time, whatever the browser does with the `name` attribute of <details>
export function unfold(el) {
  folderEls().forEach((other) => (other.open = other === el))
  syncFolderNav()
}

// The top bar of a phone names the open folder; its chevrons and the sidebar's are disabled at both ends
function syncFolderNav() {
  const name = $("#yourss-folder-name")
  if (!name) {
    return
  }
  const open = folderEls().findIndex((el) => el.open)
  name.textContent = open < 0 ? "" : $(".yourss-label", folderEls()[open]).textContent
  $$('[data-action="folder-step"]').forEach((btn) => {
    const target = open + Number(btn.dataset.step)
    btn.disabled = open < 0 || target < 0 || target >= folderEls().length
  })
}

// Open the previous or the next folder, like a tap on its row: nothing happens at both ends.
// The direction is kept on <html> until the swap settles: the CSS slides the content that way.
export function stepFolder(step) {
  const els = folderEls()
  const target = els.findIndex((el) => el.open) + step
  if (els.length > 0 && target >= 0 && target < els.length) {
    document.documentElement.dataset.slide = step > 0 ? "next" : "prev"
    showFolder(els[target].dataset.folder, { push: true })
  }
}
const clearSlide = () => delete document.documentElement.dataset.slide
// The swap settles when the animation starts: the direction stays until the view transition ends
// A transition cut short by the next swap rejects its promise: the direction is cleared either way
on("htmx:afterSettle", () => (document.activeViewTransition?.finished ?? Promise.resolve()).then(clearSlide, clearSlide))
on("htmx:responseError", clearSlide)
on("htmx:sendError", clearSlide)

// Open a folder and load its Home: through a click on its row (htmx pushes the URL), or silently for the URL of a load,
// which `replace` completes.
export function showFolder(name, { push = false, replace } = {}) {
  const el = folderEl(name)
  unfold(el)
  const row = $("summary", el)
  if (push) {
    row.click()
  } else {
    htmx.ajax("GET", row.getAttribute("hx-get"), { target: "#yourss-content", replace })
  }
}

// Open the folder of the URL. Without one, the last folder shown of this page, else its first one.
export function syncFolderFromUrl() {
  if (folderEls().length === 0) {
    syncFolderNav()
    return
  }
  const name = folderFromUrl()
  // A page without any channel shows how to start, there is nothing to load
  if (showStart(name)) {
    syncFolderNav()
    return
  }
  if (name === null) {
    const target = (folderEl(store.get(lastFolderKey())) ?? folderEls()[0]).dataset.folder
    const address = listenInUrl() ? withListen(folderAddress(target)) : folderAddress(target)
    // The address of an exported page stays: it is there to be bookmarked, or waits for an answer
    showFolder(target, atItsAddress() ? {} : { replace: address })
  } else if (folderLoaded(name) && !$("#yourss-start-page")) {
    unfold(folderEl(name))
    rememberFolder(name)
  } else {
    showFolder(name)
  }
}

// A folder Home just settled: it is the folder to remember, its cards are the feed, then the URL may name a channel inside it.
on("htmx:afterSettle", (event) => {
  const shown = $("#yourss-content [data-folder-page]")
  if (event.detail.target?.id === "yourss-content" && shown) {
    rememberFolder(shown.dataset.folderPage)
    captureFeed()
    syncChannelFromUrl()
  }
})
