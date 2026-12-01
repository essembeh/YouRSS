/**
 * The page of a visitor: what it holds, its rules and its storage (`yourss-page` in localStorage). Nothing is shown here.
 */
import { $$, counted, session, store, tell } from "yourss/core"

export const isOwnPage = "ownPage" in document.body.dataset

const VERSION = 1
const SUBSCRIPTION = /^(?:UC[\w-]{22}|PL[\w-]{32})$/
// The page of a first visit, saved with its first change; a page always has a folder
const DEFAULT_NAME = "My page"
const firstPage = () => ({ version: VERSION, name: DEFAULT_NAME, folders: [{ name: "Homepage", channels: [] }] })
// Whatever its name: renaming it is not filling it
export const isFirstPage = ({ folders }) => JSON.stringify(folders) === JSON.stringify(firstPage().folders)

export const maxChannels = () => Number(document.body.dataset.folderMax)

/* ---------- model ---------- */
// The same rule as the server (routers/schema.py): a path segment, and no separator of the exported address
const NAME_LENGTH = 32
const FORBIDDEN = /[/\\;:,\p{Cc}\p{Cs}]/u

export function nameError(name) {
  if (name === "" || [...name].length > NAME_LENGTH) {
    return `A name holds 1 to ${NAME_LENGTH} characters`
  }
  if (FORBIDDEN.test(name) || name === "." || name === "..") {
    return "A name cannot be . or .., nor hold / \\ ; : ,"
  }
  return null
}

// Composed, trimmed, its spaces collapsed: two names that look the same are the same
export const cleanName = (text) => text.normalize("NFC").trim().replace(/\s+/g, " ")

// A clean copy of an untrusted config, or an error naming what is wrong
export function parsed(raw) {
  if (raw?.version !== VERSION || !Array.isArray(raw.folders)) {
    throw new Error("this is not a YouRSS configuration")
  }
  const folders = raw.folders.map((folder) => {
    if (typeof folder?.name !== "string" || nameError(folder.name) !== null) {
      throw new Error("a folder has an invalid name")
    }
    if (!Array.isArray(folder.channels) || !folder.channels.every((id) => typeof id === "string" && SUBSCRIPTION.test(id))) {
      throw new Error(`${folder.name} holds an invalid channel`)
    }
    if (new Set(folder.channels).size !== folder.channels.length) {
      throw new Error(`${folder.name} holds the same channel twice`)
    }
    return { name: folder.name, channels: [...folder.channels] }
  })
  if (new Set(folders.map((folder) => folder.name)).size !== folders.length) {
    throw new Error("two folders have the same name")
  }
  if (folders.length === 0) {
    throw new Error("it holds no folder")
  }
  const { name = DEFAULT_NAME } = raw
  if (typeof name !== "string" || nameError(name) !== null) {
    throw new Error("the page has an invalid name")
  }
  return { version: VERSION, name, folders }
}

// What comes from elsewhere: its names cleaned as if they were typed here, and held to the limit
export function imported(raw) {
  const cleaned = (item) => (typeof item?.name === "string" ? { ...item, name: cleanName(item.name) } : item)
  const page = cleaned(raw)
  return withinLimit(parsed(Array.isArray(page?.folders) ? { ...page, folders: page.folders.map(cleaned) } : page))
}

export const decodedLink = (fragment) => decoded(decodeURIComponent(fragment))

// Only what comes from elsewhere is held to the limit: lowering it must not lose the folders already here
export function withinLimit(config) {
  const crowded = config.folders.find((folder) => folder.channels.length > maxChannels())
  if (crowded) {
    throw new Error(`${crowded.name} holds more than the ${maxChannels()} channels this instance allows`)
  }
  return config
}

const copied = ({ name, channels }) => ({ name, channels: [...channels] })

// The page with the folders of another one, in its order, without moving those already here (landing-page.md §6).
// A page still as on a first visit becomes the other one.
export function withFolders(page, others) {
  if (isFirstPage(page)) {
    return { ...page, folders: others.map(copied) }
  }
  const folders = page.folders.map(copied)
  const indexOf = ({ name }) => folders.findIndex((folder) => folder.name.toLowerCase() === name.toLowerCase())
  for (const [rank, other] of others.entries()) {
    const index = indexOf(other)
    if (index >= 0) {
      folders[index].channels = [...new Set([...folders[index].channels, ...other.channels])]
    } else if (rank > 0) {
      folders.splice(indexOf(others[rank - 1]) + 1, 0, copied(other))
    } else {
      const next = others.map(indexOf).find((position) => position >= 0) ?? folders.length
      folders.splice(next, 0, copied(other))
    }
  }
  return { ...page, folders }
}

export function readPage() {
  try {
    return parsed(JSON.parse(store.get("page")))
  } catch {
    return firstPage()
  }
}

// A page this version cannot read is put aside before the first one takes its place
function keepUnreadable() {
  const text = store.get("page")
  try {
    parsed(JSON.parse(text))
  } catch {
    if (text !== null) {
      store.set("page-unreadable", text)
    }
  }
}

export function savePage(config, { exported = false } = {}) {
  const text = JSON.stringify(config)
  keepUnreadable()
  store.set("page", text)
  store.set("page-dirty", exported ? "0" : "1")
  if (store.get("page") !== text) {
    tell("Nothing was saved", "This browser refuses to store your folders (private mode or full storage).")
    return false
  }
  navigator.storage?.persist?.().catch(() => {})
  return true
}

/* ---------- shared formats ---------- */
// `My page;music:UC…,PL…;tech:UC…`: the name of the page first. Names and ids never hold a separator
const encoded = (config) =>
  [
    encodeURIComponent(config.name),
    ...config.folders.map((folder) => `${encodeURIComponent(folder.name)}:${folder.channels.join(",")}`),
  ].join(";")

function decoded(text) {
  const [name, ...parts] = text.split(";")
  const folders = parts.map((part) => {
    const [folder, channels = ""] = part.split(":")
    return { name: folder, channels: channels.split(",").filter(Boolean) }
  })
  return { version: VERSION, name, folders }
}

export function markDirty() {
  const dirty = portablePage ? addresses("edited").includes(location.hash) : store.get("page-dirty") === "1"
  const buttons = '[data-action="page-menu"], [data-action="export"], .yourss-topbar .yourss-icon-btn[data-action="menu"]'
  $$(buttons).forEach((el) => el.classList.toggle("is-dirty", dirty))
}

/* ---------- the page of an address, `#page=…`: it lives there only (docs/specs/landing-page.md §4) ---------- */
export const PAGE_PREFIX = "#page="
export const atPageAddress = () => isOwnPage && location.hash.startsWith(PAGE_PREFIX)
export const pageAddress = () => `${location.origin}/${PAGE_PREFIX}${encoded(shownPage())}`

export const newPageAddress = (name) => `/${PAGE_PREFIX}${encoded({ ...firstPage(), name })}`

function readAddress() {
  let page
  try {
    page = decodedLink(location.hash.slice(PAGE_PREFIX.length))
  } catch {
    return { problem: "this address is damaged" }
  }
  try {
    return { config: imported(page) }
  } catch (error) {
    return { problem: error.message }
  }
}

// Read once: another address is another load (initOwnPage)
export const { config: portablePage = null, problem: linkProblem = null } = atPageAddress() ? readAddress() : {}
export const shownPage = () => (portablePage ? structuredClone(portablePage) : readPage())
// The addresses inside a portable page carry it too
export const withPortablePage = (address) => (portablePage && address.startsWith("/?") && !address.includes("#") ? address + location.hash : address)

// A subscription of two folders counts once
export const sizeText = (config) => `${counted(config.folders.length, "folder")}, ${counted(new Set(config.folders.flatMap((folder) => folder.channels)).size, "subscription")}`
export const pageName = (config) => `YouRSS: ${config.name}`

/* ---------- addresses: every change loads the page again ---------- */
export const folderPath = (name) => `/?f=${encodeURIComponent(name)}`
export const go = (name) => location.assign(name ? folderPath(name) : "/")

// A page always has a folder
export const resetFolders = (config) => (config.folders = firstPage().folders)

// Saves the page shown and opens one of its folders. An edited address is another address: going back undoes it
export function saveShown(config, name) {
  if (portablePage) {
    askToBookmark()
    const hash = PAGE_PREFIX + encoded(config)
    const edited = addresses("edited")
    // Coming back by hand to an address the edits started from, or exported, is no change
    if (!edited.includes(location.hash)) {
      keepAddress("kept", location.hash)
    }
    if (!addresses("kept").includes(hash)) {
      keepAddress("edited", hash)
    }
    location.assign((name ? folderPath(name) : "/") + hash)
    return true
  }
  const saved = savePage(config)
  if (saved) {
    go(name)
  }
  return saved
}

/* ---------- the addresses of this tab: `edited` made by an edit and not exported, `kept` the others edits came from ---------- */
const MAX_ADDRESSES = 50

function addresses(key) {
  try {
    return JSON.parse(session.get(key)) ?? []
  } catch {
    return []
  }
}

const setAddresses = (key, list) => session.set(key, JSON.stringify(list.slice(-MAX_ADDRESSES)))
const without = (key, address) => addresses(key).filter((other) => other !== address)
const keepAddress = (key, address) => setAddresses(key, [...without(key, address), address])

// The page shown has a copy elsewhere: no dot until its next change
export function markExported() {
  if (portablePage) {
    setAddresses("edited", without("edited", location.hash))
    keepAddress("kept", location.hash)
  } else {
    store.set("page-dirty", "0")
  }
  markDirty()
}

/* ---------- the reminder to bookmark, shown once by the next page ---------- */
export const askToBookmark = () => session.set("bookmark", "1")

export function bookmarkAsked() {
  const asked = session.get("bookmark") === "1"
  session.set("bookmark", "0")
  return asked
}

/* ---------- the tour, shown once by the next page: the first channels of a browser, or of a new portable page ---------- */
export const newPortable = () => session.set("new-portable", "1")

export function askForTour() {
  const wanted = portablePage ? session.get("new-portable") === "1" : store.get("tour") !== "1"
  if (wanted) {
    session.set("tour", "1")
  }
  if (portablePage) {
    session.set("new-portable", "0")
  }
}

export function tourAsked() {
  const asked = session.get("tour") === "1"
  session.set("tour", "0")
  return asked
}

// What survives the reset of the settings
export const PAGE_KEYS = ["page", "page-dirty", "page-unreadable", "tour"]
