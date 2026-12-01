/**
 * The page of a visitor copied to another browser: an address, a QR code or a JSON file (docs/specs/landing-page.md §4).
 */
import { $, ask, counted, on, sentence, tell } from "yourss/core"
import {
  PAGE_PREFIX,
  askToBookmark,
  decodedLink,
  go,
  imported,
  isFirstPage,
  portablePage,
  markExported,
  pageAddress,
  pageName,
  parsed,
  readPage,
  savePage,
  shownPage,
  sizeText,
  withFolders,
  withinLimit,
} from "yourss/page"

/* ---------- import ---------- */
// An import replaces the folders of this browser, never its settings or its watched videos
async function replaceWith(raw) {
  let config
  try {
    config = imported(raw)
  } catch (error) {
    await tell("Import refused", sentence(error.message))
    return false
  }
  const current = readPage()
  if (JSON.stringify(current) === JSON.stringify(config)) {
    await tell("Nothing to import", "This page is already the one of this browser.")
    return false
  }
  const question = `Replace the folders of this browser with the page ${config.name} (${sizeText(config)})?`
  if (!isFirstPage(current) && !(await ask("Import a page", question, "Replace"))) {
    return false
  }
  return savePage(config, { exported: true })
}

// What follows `#page=` in the link of a QR code; true when it was imported
async function importText(text) {
  let config
  try {
    config = decodedLink(text)
  } catch {
    await tell("Import refused", "This address is damaged.")
    return false
  }
  return replaceWith(config)
}

/* ---------- export dialog ---------- */
const ADDRESS_TILE = '[data-action="export-copy"]'

function openAddress() {
  askToBookmark()
  markExported()
  const url = pageAddress()
  const here = location.href === url
  location.assign(url)
  // Nothing loads when the address is already this one: the notice needs a page
  if (here) {
    location.reload()
  }
}

function openExport() {
  document.body.classList.remove("menu-open")
  const dialog = $("#yourss-export")
  $("#yourss-export-url").value = pageAddress()
  $("#yourss-export-url-box").hidden = true
  const tile = $(ADDRESS_TILE)
  tile.href = pageAddress()
  $("small", tile).textContent = "Copy or drag"
  $("#yourss-export-qr-box").hidden = true
  $("#yourss-export-qr").classList.remove("is-full")
  $("#yourss-export-qr-error").hidden = true
  const crowded = $("#yourss-export-limit")
  crowded.hidden = true
  try {
    withinLimit(shownPage())
  } catch (error) {
    crowded.textContent = `${sentence(error.message)} It would refuse this copy.`
    crowded.hidden = false
  }
  dialog.showModal()
}

// The tile is a link only to be dragged to the bookmarks: a click, or the space bar, copies
on("click", (event) => {
  if (event.target.closest(ADDRESS_TILE)) {
    event.preventDefault()
  }
})

on("keydown", (event) => {
  if (event.key === " " && event.target.matches(ADDRESS_TILE)) {
    event.preventDefault()
    event.target.click()
  }
})

// The bookmark is named after the page, not after the text of the tile
on("dragstart", (event) => {
  const tile = event.target.closest?.(ADDRESS_TILE)
  if (tile) {
    const name = pageName(shownPage())
    event.dataTransfer.setData("text/x-moz-url", `${tile.href}\n${name}`)
    event.dataTransfer.setData("text/uri-list", tile.href)
    const link = document.createElement("a")
    link.href = tile.href
    link.textContent = name
    event.dataTransfer.setData("text/html", link.outerHTML)
    event.dataTransfer.setData("text/plain", tile.href)
  }
})

on("dragend", (event) => {
  if (event.target.closest?.(ADDRESS_TILE) && event.dataTransfer.dropEffect !== "none") {
    markExported()
  }
})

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
  if (copied) {
    markExported()
  }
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

const downloadJson = () => download(new Blob([JSON.stringify(shownPage(), null, 2)], { type: "application/json" }), "yourss.json")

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
  const start = text.indexOf(PAGE_PREFIX)
  if (start < 0) {
    tell("Import refused", "This QR code does not hold a YouRSS page.")
  } else if (await importText(text.slice(start + PAGE_PREFIX.length))) {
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

/* ---------- the folders of a user or of an address, added to the page of the visitor ---------- */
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
    const { missing, ...config } = await response.json()
    answer = { missing: [...missing], folders: parsed(config).folders }
  } catch {
    refuse("The folders of this page could not be read, try again in a moment.")
    return
  }
  const missing = answer.missing.length > 0 ? ` Not found on Youtube, left out: ${answer.missing.join(", ")}.` : ""
  const { name } = el.dataset
  const source = { of: ` of ${name}`, after: `, and later changes of ${name} will not follow` }
  await addFolders(answer.folders, source, missing)
}

// Each folder counts: a channel already in another one is added too
const placed = ({ folders }) => folders.reduce((total, folder) => total + folder.channels.length, 0)

async function addFolders(folders, { of = "", after = "" } = {}, missing = "") {
  const page = readPage()
  const merged = withFolders(page, folders)
  // A folder already over the limit is left alone, unless it grows
  const grown = merged.folders.filter(({ name, channels }) => !page.folders.some((folder) => folder.name === name && folder.channels.length >= channels.length))
  try {
    withinLimit({ folders: grown })
  } catch (error) {
    refuse(sentence(error.message))
    return
  }
  if (JSON.stringify(merged) === JSON.stringify(page)) {
    refuse(`Your page already holds these subscriptions.${missing}`)
    return
  }
  const first = isFirstPage(page)
  const added = `${counted(merged.folders.length - (first ? 0 : page.folders.length), "new folder")} and ${counted(placed(merged) - placed(page), "subscription")}`
  const question = `Add ${added}${of} to your page? Nothing of yours is removed${after}.${missing}`
  // Read again: another tab may have changed it meanwhile
  if ((await ask("Add to my page", question, "Add")) && savePage(withFolders(readPage(), folders))) {
    go(null)
  }
}

const addPortable = () => addFolders(portablePage.folders)

async function replaceByPortable() {
  if (await replaceWith(portablePage)) {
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
  "zoom-qr": (el) => $("img", el).classList.toggle("is-full"),
  "add-user": addUser,
  "add-portable": addPortable,
  "replace-by-portable": replaceByPortable,
  "import": () => $("#yourss-import-file").click(),
}
