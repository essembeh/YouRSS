/**
 * The page of a visitor copied to another browser: an address, a QR code or a JSON file (docs/specs/landing-page.md §4).
 */
import { $, ask, counted, on, store, tell } from "yourss/core"
import { decoded, encoded, firstPage, go, isOwnPage, markDirty, parsed, readPage, savePage, withFolders, withinLimit } from "yourss/page"

const IMPORT_PREFIX = "#import="
const exportUrl = () => `${location.origin}/${IMPORT_PREFIX}${encoded(readPage())}`

/* ---------- import ---------- */
const sentence = (text) => `${text[0].toUpperCase()}${text.slice(1)}.`

// An import replaces the folders of this browser, never its settings or its watched videos
async function replaceWith(raw) {
  let config
  try {
    config = withinLimit(parsed(raw))
  } catch (error) {
    await tell("Import refused", sentence(error.message))
    return false
  }
  const current = readPage()
  if (JSON.stringify(current) === JSON.stringify(config)) {
    await tell("Nothing to import", "This page is already the one of this browser.")
    return false
  }
  const channels = config.folders.reduce((total, folder) => total + folder.channels.length, 0)
  const summary = `${counted(config.folders.length, "folder")} and ${counted(channels, "channel")}`
  const question = `Replace the folders of this browser with ${summary}?`
  // Nothing is awaited on a first visit: the page is saved before it is drawn
  if (JSON.stringify(current) !== JSON.stringify(firstPage()) && !(await ask("Import a page", question, "Replace"))) {
    return false
  }
  return savePage(config, { exported: true })
}

// The address of the page as it is now, opened to be bookmarked: it stays in the address bar
export const atItsAddress = () => isOwnPage && location.hash.startsWith(IMPORT_PREFIX)

function holdsThisPage(text) {
  try {
    return JSON.stringify(parsed(decoded(decodeURIComponent(text)))) === JSON.stringify(readPage())
  } catch {
    return false
  }
}

// Out of the address bar: a reload must not import it again
const forgetAddress = () => history.replaceState(history.state, "", location.pathname + location.search)

export function importFromUrl() {
  if (!atItsAddress()) {
    return
  }
  const text = location.hash.slice(IMPORT_PREFIX.length)
  if (holdsThisPage(text)) {
    return
  }
  // Going back to an address older than the page is not asking for it
  if (performance.getEntriesByType("navigation")[0]?.type === "back_forward") {
    forgetAddress()
    return
  }
  const before = JSON.stringify(readPage())
  const answer = importText(text)
  if (JSON.stringify(readPage()) !== before) {
    forgetAddress()
    return
  }
  // Until the answer the address stays: leaving it for the one of a folder would close the dialog
  answer.then((imported) => {
    forgetAddress()
    if (imported) {
      go(null)
    }
  })
}

// What follows `#import=` in a link, opened or read in a QR code; true when it was imported
async function importText(text) {
  let config
  try {
    config = decoded(decodeURIComponent(text))
  } catch {
    await tell("Import refused", "This address is damaged.")
    return false
  }
  return replaceWith(config)
}

/* ---------- export dialog ---------- */
const BOOKMARK_FLAG = "yourss-bookmark"

// Once, on the page opened from the dialog
export function showBookmarkNotice() {
  try {
    const asked = sessionStorage.getItem(BOOKMARK_FLAG)
    sessionStorage.removeItem(BOOKMARK_FLAG)
    $("#yourss-bookmark-notice").hidden = !(asked && atItsAddress())
  } catch {
    /* private mode */
  }
}

function openAddress() {
  try {
    sessionStorage.setItem(BOOKMARK_FLAG, "1")
  } catch {
    /* private mode */
  }
  markExported()
  const url = exportUrl()
  const here = location.href === url
  location.assign(url)
  // Nothing loads when only the fragment is the same: the notice needs a page
  if (here) {
    location.reload()
  }
}

function markExported() {
  store.set("page-dirty", "0")
  markDirty()
}

function openExport() {
  document.body.classList.remove("menu-open")
  const dialog = $("#yourss-export")
  $("#yourss-export-url").value = exportUrl()
  $("#yourss-export-url-box").hidden = true
  $('[data-action="export-copy"] small').textContent = "Copy or open"
  $("#yourss-export-qr-box").hidden = true
  $("#yourss-export-qr").classList.remove("is-full")
  $("#yourss-export-qr-error").hidden = true
  dialog.showModal()
}

async function copyUrl(el) {
  const input = $("#yourss-export-url")
  $("#yourss-export-url-box").hidden = false
  $("#yourss-export-qr-box").hidden = $("#yourss-export-qr-error").hidden = true
  let copied = true
  try {
    await navigator.clipboard.writeText(input.value)
  } catch {
    // No clipboard access (plain http): the former way, else the address stays selected for a manual copy
    input.focus()
    input.select()
    copied = document.execCommand("copy")
  }
  $("small", el).textContent = copied ? "Copied" : "Select and copy"
  markExported()
}

function download(blob, name) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
  markExported()
}

const downloadJson = () => download(new Blob([JSON.stringify(readPage(), null, 2)], { type: "application/json" }), "yourss.json")

/* ---------- QR code: the library (static/qr-*, see CLAUDE.md) is only loaded when one is made or read ---------- */
const QUIET_ZONE = 4
// Big enough to survive a gallery or a messenger, which shrink and compress
const MODULE_PIXELS = 8

// A PNG of the text; rejected when it is too long for a QR code
async function makeQr(text) {
  const { encodeQR } = await import("yourss/qr")
  const rows = encodeQR(text, "raw", { ecc: "low", border: QUIET_ZONE })
  const canvas = document.createElement("canvas")
  canvas.width = canvas.height = rows.length * MODULE_PIXELS
  const context = canvas.getContext("2d")
  context.fillStyle = "#fff"
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.fillStyle = "#000"
  rows.forEach((row, y) =>
    row.forEach((dark, x) => dark && context.fillRect(x * MODULE_PIXELS, y * MODULE_PIXELS, MODULE_PIXELS, MODULE_PIXELS)),
  )
  return new Promise((resolve, reject) => canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("no image"))), "image/png"))
}

// Shown as an image, for the browser to save it (long press, right click)
async function showQr() {
  const img = $("#yourss-export-qr")
  let blob = null
  try {
    blob = await makeQr($("#yourss-export-url").value)
    URL.revokeObjectURL(img.src)
    img.src = URL.createObjectURL(blob)
    markExported()
  } catch {
    /* too long for a QR code */
  }
  $("#yourss-export-url-box").hidden = true
  $("#yourss-export-qr-box").hidden = blob === null
  $("#yourss-export-qr-error").hidden = blob !== null
}

const READ_MAX_SIDE = 2560

// The text of the QR code of an image, read in the browser: the image goes nowhere
async function readQr(file) {
  const bitmap = await createImageBitmap(file)
  const scale = Math.min(1, READ_MAX_SIDE / Math.max(bitmap.width, bitmap.height))
  const canvas = document.createElement("canvas")
  canvas.width = Math.max(1, Math.round(bitmap.width * scale))
  canvas.height = Math.max(1, Math.round(bitmap.height * scale))
  const context = canvas.getContext("2d", { willReadFrequently: true })
  // A transparent image is read on white
  context.fillStyle = "#fff"
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
  bitmap.close()
  const { decodeQR } = await import("yourss/qr-decode")
  return decodeQR(context.getImageData(0, 0, canvas.width, canvas.height), { effort: Infinity, timeLimit: 3000 })
}

// Only the folders of the link are read, whatever its site: the address of a QR code is never opened
async function importImage(file) {
  let text
  try {
    text = await readQr(file)
  } catch {
    tell("Import refused", "No QR code could be read in this image.")
    return
  }
  const start = text.indexOf(IMPORT_PREFIX)
  if (start < 0) {
    tell("Import refused", "This QR code does not hold a YouRSS page.")
  } else if (await importText(text.slice(start + IMPORT_PREFIX.length))) {
    go(null)
  }
}

async function importFile(file) {
  if (file.type.startsWith("image/")) {
    await importImage(file)
    return
  }
  let config
  try {
    config = JSON.parse(await file.text())
  } catch {
    tell("Import refused", "This file is neither a JSON file nor an image.")
    return
  }
  if (await replaceWith(config)) {
    go(null)
  }
}

on("change", (event) => {
  if (event.target.id === "yourss-import-file" && event.target.files[0]) {
    importFile(event.target.files[0])
    event.target.value = ""
  }
})

/* ---------- the folders of a user, added to the page of the visitor ---------- */
const sizeOf = ({ folders }) => ({ folders: folders.length, channels: folders.reduce((total, folder) => total + folder.channels.length, 0) })

const refuse = (text) => tell("Nothing was added", text)

async function addUser(el) {
  let answer
  try {
    const response = await fetch(el.dataset.url)
    // Logged out meanwhile: the page shows its login form
    if (response.status === 401) {
      location.reload()
      return
    }
    if (!response.ok) {
      throw new Error(`error ${response.status}`)
    }
    answer = await response.json()
  } catch {
    refuse("The folders of this page could not be read, try again in a moment.")
    return
  }
  const { folders } = parsed(answer)
  const page = readPage()
  const merged = withFolders(page, folders)
  try {
    withinLimit(merged)
  } catch (error) {
    refuse(sentence(error.message))
    return
  }
  const missing = answer.missing.length > 0 ? ` Not found on Youtube, left out: ${answer.missing.join(", ")}.` : ""
  if (JSON.stringify(merged) === JSON.stringify(page)) {
    refuse(`Your page already holds these subscriptions.${missing}`)
    return
  }
  const [before, after] = [sizeOf(page), sizeOf(merged)]
  const first = JSON.stringify(page) === JSON.stringify(firstPage())
  const added = `${counted(after.folders - (first ? 0 : before.folders), "new folder")} and ${counted(after.channels - before.channels, "subscription")}`
  const question = `Add ${added} of ${el.dataset.name} to your page? Nothing of yours is removed, and later changes of ${el.dataset.name} will not follow.${missing}`
  // Read again: another tab may have changed it meanwhile
  if ((await ask("Add to my page", question, "Add")) && savePage(withFolders(readPage(), folders))) {
    go(null)
  }
}

// The commands of the export and of the import, merged in those of the page
export const shareActions = {
  "export": openExport,
  "export-open": openAddress,
  "export-copy": copyUrl,
  "export-json": downloadJson,
  "export-qr": showQr,
  "zoom-qr": (el) => el.classList.toggle("is-full"),
  "add-user": addUser,
  "import": () => $("#yourss-import-file").click(),
}
