/**
 * The page of a visitor: what it holds, its rules and its storage (`yourss-page` in localStorage). Nothing is shown here.
 */
import { $$, store, tell } from "yourss/core"

export const isOwnPage = "ownPage" in document.body.dataset

const VERSION = 1
const SUBSCRIPTION = /^(?:UC[\w-]{22}|PL[\w-]{32})$/
// The page of a first visit, saved with its first change; a page always has a folder
export const firstPage = () => ({ version: VERSION, folders: [{ name: "Homepage", channels: [] }] })

export const maxChannels = () => Number(document.body.dataset.pageMax)

/* ---------- model ---------- */
// The same rule as the server (routers/schema.py): a path segment, and no separator of the exported address
const NAME_LENGTH = 32
const FORBIDDEN = /[/\\;:,\p{Cc}\p{Cs}]/u

export function nameError(name) {
  if (name === "" || [...name].length > NAME_LENGTH) {
    return `A folder name holds 1 to ${NAME_LENGTH} characters`
  }
  if (FORBIDDEN.test(name) || name === "." || name === "..") {
    return "A folder name cannot be . or .., nor hold / \\ ; : ,"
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
  return { version: VERSION, folders }
}

// Only what comes from elsewhere is held to the limit: lowering it must not lose the folders already here
export function withinLimit(config) {
  const crowded = config.folders.find((folder) => folder.channels.length > maxChannels())
  if (crowded) {
    throw new Error(`${crowded.name} holds more than the ${maxChannels()} channels this instance allows`)
  }
  return config
}

// The page with the folders of another one, in its order, without moving those already here (landing-page.md §6).
// A page still as on a first visit becomes the other one.
export function withFolders(page, others) {
  if (JSON.stringify(page) === JSON.stringify(firstPage())) {
    return { version: VERSION, folders: others }
  }
  const folders = page.folders.map((folder) => ({ name: folder.name, channels: [...folder.channels] }))
  const indexOf = ({ name }) => folders.findIndex((folder) => folder.name.toLowerCase() === name.toLowerCase())
  for (const [rank, other] of others.entries()) {
    const index = indexOf(other)
    if (index >= 0) {
      folders[index].channels = [...new Set([...folders[index].channels, ...other.channels])]
    } else if (rank > 0) {
      folders.splice(indexOf(others[rank - 1]) + 1, 0, other)
    } else {
      const next = others.map(indexOf).find((position) => position >= 0) ?? folders.length
      folders.splice(next, 0, other)
    }
  }
  return { version: VERSION, folders }
}

export function readPage() {
  try {
    return parsed(JSON.parse(store.get("page")))
  } catch {
    return firstPage()
  }
}

export function savePage(config, { exported = false } = {}) {
  const text = JSON.stringify(config)
  store.set("page", text)
  store.set("page-dirty", exported ? "0" : "1")
  if (store.get("page") !== text) {
    tell("Nothing was saved", "This browser refuses to store your folders (private mode or full storage).")
    return false
  }
  return true
}

/* ---------- shared formats ---------- */
// `1;music:UC…,PL…;tech:UC…`: names and ids never hold a separator, only the names need an encoding
export const encoded = (config) =>
  [config.version, ...config.folders.map((folder) => `${encodeURIComponent(folder.name)}:${folder.channels.join(",")}`)].join(";")

export function decoded(text) {
  const [version, ...parts] = text.split(";")
  const folders = parts.map((part) => {
    const [name, channels = ""] = part.split(":")
    return { name, channels: channels.split(",").filter(Boolean) }
  })
  return { version: Number(version), folders }
}

export const markDirty = () =>
  $$('[data-action="page-menu"], [data-action="export"]').forEach((el) => el.classList.toggle("is-dirty", store.get("page-dirty") === "1"))

/* ---------- addresses: every change loads the page again ---------- */
export const folderPath = (name) => `/?f=${encodeURIComponent(name)}`
export const go = (name) => location.assign(name ? folderPath(name) : "/")

// The keys of this page survive the reset of the settings
export const PAGE_KEYS = ["page", "page-dirty"]
