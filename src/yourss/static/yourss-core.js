/**
 * Shared helpers: DOM queries, the localStorage wrapper, the videos of the page.
 */
export const $ = (selector, root = document) => root.querySelector(selector)
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)]
export const on = (name, handler, options) => document.addEventListener(name, handler, options)
// "1 folder", "2 folders"
export const counted = (count, what) => `${count} ${what}${count === 1 ? "" : "s"}`

/* ---------- storage: plain strings under a `yourss-` prefix, never fatal ---------- */
export const store = {
  get(key) {
    try {
      return localStorage.getItem(`yourss-${key}`)
    } catch {
      return null
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(`yourss-${key}`, value)
    } catch {
      /* private mode */
    }
  },
  // Every key but those named in `keep`
  clear(keep = []) {
    try {
      Object.keys(localStorage)
        .filter((key) => key.startsWith("yourss-") && !keep.includes(key.slice("yourss-".length)))
        .forEach((key) => localStorage.removeItem(key))
    } catch {
      /* private mode */
    }
  },
}

// On / off settings, off until the user turns them on, except those on by default; a toggle stores "1" or "0"
const FLAG_DEFAULTS = { dock: "1" }
export const flag = (name) => (store.get(name) ?? FLAG_DEFAULTS[name] ?? "0") === "1"

// The listen mode (yourss-listen.js) is on: the player stays in its mini player, the cards are a queue
export const listening = () => document.body.classList.contains("listening")

/* ---------- videos of the page ---------- */
export const videoOf = (el) => el.closest(".yourss-video")
export const videoById = (id) => $(`#yourss-video-${CSS.escape(id)}`)
export const visibleVideos = () => $$(".yourss-video").filter((el) => el.offsetParent !== null)

/* ---------- keyboard focus on a card ---------- */
export const focusedVideo = () => $(".yourss-video.is-focused")

export function focusVideo(video, scroll = true) {
  $$(".yourss-video.is-focused").forEach((el) => el.classList.remove("is-focused"))
  video?.classList.add("is-focused")
  if (video && scroll) {
    video.scrollIntoView({ block: "nearest", behavior: "smooth" })
  }
}

/* ---------- questions and messages, in the theme: never the native confirm() and alert(), which block ---------- */
let lastAnswer = Promise.resolve()

// Resolves to true when the button `ok` was chosen; one at a time, those asked meanwhile wait for their turn
function showAsk({ title, text, ok, cancel }) {
  const shown = () =>
    new Promise((resolve) => {
      const dialog = $("#yourss-ask")
      $("strong", dialog).textContent = title
      $("p", dialog).textContent = text
      $('[value="ok"]', dialog).textContent = ok
      $('[value=""]', dialog).hidden = !cancel
      dialog.returnValue = ""
      dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true })
      dialog.showModal()
      // Nothing is lost by a hasty Enter
      $(cancel ? '[value=""]' : '[value="ok"]', dialog).focus()
    })
  lastAnswer = lastAnswer.then(shown)
  return lastAnswer
}

export const ask = (title, text, ok) => showAsk({ title, text, ok, cancel: true })
export const tell = (title, text) => showAsk({ title, text, ok: "OK", cancel: false })
