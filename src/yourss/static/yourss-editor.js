/**
 * The page of a visitor on screen: its folders in the sidebar, their menus and dialogs. The server only ever sees the
 * channels of the folder being opened (docs/specs/landing-page.md).
 */
import { $, $$, ask, counted, on } from "yourss/core"
import { cleanName, folderPath, go, isOwnPage, markDirty, maxChannels, nameError, readPage, savePage } from "yourss/page"
import { importFromUrl, atItsAddress, shareActions, showBookmarkNotice } from "yourss/share"

/* ---------- sidebar ---------- */

function folderRow({ name, channels }) {
  const row = $("#yourss-folder-template").content.firstElementChild.cloneNode(true)
  const summary = $("summary", row)
  const list = $("ul", row)
  row.dataset.folder = name
  summary.title = `The latest videos of ${name}`
  summary.setAttribute("hx-get", `/htmx/folder/${encodeURIComponent(name)}?ids=${channels.join(",")}`)
  summary.setAttribute("hx-push-url", folderPath(name))
  $(".yourss-label", summary).textContent = name
  $("[data-folder-count]", row).dataset.folderCount = name
  list.id = `yourss-folder-list-${name}`
  list.dataset.folderList = name
  return row
}

// Runs before the folder of the URL is opened: the rows it looks for must exist
export function initOwnPage() {
  if (!isOwnPage) {
    return
  }
  importFromUrl()
  // A link opened in a tab already on this address only changes its fragment: the page does not load again
  window.addEventListener("hashchange", () => {
    if (atItsAddress()) {
      location.reload()
    }
  })
  const { folders } = readPage()
  const holder = $("#yourss-own-folders")
  holder.replaceChildren(...folders.map(folderRow))
  htmx.process(holder)
  markDirty()
  showBookmarkNotice()
  navigator.storage?.persist?.().catch(() => {})
}

// A page without any channel shows how to start, with `name` (else the first folder) as the folder to fill
export function showStart(name) {
  const start = $("#yourss-start-page")
  const { folders } = isOwnPage ? readPage() : { folders: [] }
  if (!start || folders.some((folder) => folder.channels.length > 0)) {
    return false
  }
  const target = name ?? folders[0].name
  start.hidden = false
  start.dataset.folder = target
  $("[data-start-target]", start).textContent = target
  $$("details.yourss-folder").forEach((row) => (row.open = row.dataset.folder === target))
  return true
}

/* ---------- editing: every change reloads the page ---------- */

const openFolder = () => $("details.yourss-folder[open]")?.dataset.folder ?? null

// Creates a folder, or renames the one it was opened for
function openFolderDialog(renamed = null) {
  const dialog = $("#yourss-folder-dialog")
  const form = $("form", dialog)
  form.reset()
  $(".yourss-add-error", form).hidden = true
  if (renamed === null) {
    delete dialog.dataset.rename
  } else {
    dialog.dataset.rename = renamed
    form.elements.name.value = renamed
  }
  $("strong", dialog).textContent = renamed === null ? "New folder" : `Rename ${renamed}`
  $(".yourss-add-submit", dialog).textContent = renamed === null ? "Create" : "Rename"
  document.body.classList.remove("menu-open")
  dialog.showModal()
  form.elements.name.select()
}

const newFolder = () => openFolderDialog()

// Why the folder cannot take this name, or null once it is saved
function saveName(renamed, name) {
  const config = readPage()
  const folder = renamed === undefined ? null : config.folders.find((item) => item.name === renamed)
  const same = (item) => item !== folder && item.name.toLowerCase() === name.toLowerCase()
  if (nameError(name) !== null) {
    return nameError(name)
  }
  if (config.folders.some(same)) {
    return `The folder ${name} already exists`
  }
  if (folder === undefined) {
    return `The folder ${renamed} no longer exists`
  }
  if (folder) {
    folder.name = name
  } else {
    config.folders.push({ name, channels: [] })
  }
  return savePage(config) ? null : "Nothing was saved"
}

on("submit", (event) => {
  const form = event.target
  if (!form.matches(".yourss-folder-form")) {
    return
  }
  event.preventDefault()
  const renamed = form.closest("dialog").dataset.rename
  const name = cleanName(form.elements.name.value)
  const problem = saveName(renamed, name)
  if (problem !== null) {
    const error = $(".yourss-add-error", form)
    error.textContent = problem
    error.hidden = false
  } else {
    // The folder shown stays the one shown, under its new name when it is the one renamed
    go(renamed === undefined || openFolder() === renamed ? name : openFolder())
  }
})

function moveFolder(el) {
  const config = readPage()
  const from = config.folders.findIndex((folder) => folder.name === menuFolder())
  const to = from + Number(el.dataset.step)
  if (from >= 0 && config.folders[to]) {
    config.folders.splice(to, 0, ...config.folders.splice(from, 1))
    if (savePage(config)) {
      go(openFolder())
    }
  }
}

async function removeFolder() {
  const name = menuFolder()
  const count = readPage().folders.find((folder) => folder.name === name)?.channels.length ?? 0
  const what = count === 0 ? "" : ` and its ${counted(count, "subscription")}`
  if (await ask("Delete the folder", `Delete ${name}${what}?`, "Delete")) {
    const config = readPage()
    config.folders = config.folders.filter((folder) => folder.name !== name)
    if (savePage(config)) {
      go(openFolder() === name ? null : openFolder())
    }
  }
}

/* ---------- menus: the avatar's and the folders', placed under the button that opened them ---------- */
const menuFolder = () => $("#yourss-folder-menu").dataset.folder
const MENU_BUTTONS = '[data-action="page-menu"], [data-action="folder-menu"]'

const expandedButton = () => $(`:is(${MENU_BUTTONS})[aria-expanded="true"]`)

function closeMenus() {
  const expanded = expandedButton()
  $$(".yourss-account-menu").forEach((menu) => (menu.hidden = true))
  expanded?.setAttribute("aria-expanded", "false")
  return expanded
}

function toggleMenu(btn, menu) {
  if (closeMenus() === btn) {
    return
  }
  menu.hidden = false
  btn.setAttribute("aria-expanded", "true")
  const GAP = 6
  const box = btn.getBoundingClientRect()
  menu.dataset.top = box.top
  const left = Math.min(btn.dataset.align === "left" ? box.left : box.right - menu.offsetWidth, window.innerWidth - menu.offsetWidth - GAP)
  // Above its button when there is no room below
  const below = box.bottom + GAP + menu.offsetHeight <= window.innerHeight
  menu.style.left = `${Math.max(GAP, left)}px`
  menu.style.top = `${Math.max(GAP, below ? box.bottom + GAP : box.top - GAP - menu.offsetHeight)}px`
}

function openFolderMenu(btn) {
  const menu = $("#yourss-folder-menu")
  const name = btn.closest("[data-folder]").dataset.folder
  const names = readPage().folders.map((folder) => folder.name)
  menu.dataset.folder = name
  $('[data-step="-1"]', menu).disabled = names.indexOf(name) <= 0
  $('[data-step="1"]', menu).disabled = names.indexOf(name) === names.length - 1
  toggleMenu(btn, menu)
}

// Registered before the click handler of yourss.js, which runs the command: a choice, or a click elsewhere, closes the menu
on("click", (event) => {
  if (!event.target.closest(MENU_BUTTONS) && !(event.target.closest(".yourss-account-menu") && !event.target.closest("[data-action]"))) {
    closeMenus()
  }
})
on("keydown", (event) => {
  const btn = event.key === "Escape" ? closeMenus() : null
  if (btn) {
    // Nothing else of the page closes with it
    event.stopImmediatePropagation()
    btn.focus()
  }
})
// A menu does not follow its button: it closes when a scroll moves it, the page scrolls without moving the sidebar
function closeMovedMenu() {
  const menu = $(".yourss-account-menu:not([hidden])")
  const btn = menu && expandedButton()
  if (btn && Math.abs(btn.getBoundingClientRect().top - Number(menu.dataset.top)) > 1) {
    closeMenus()
  }
}
on("scroll", closeMovedMenu, { capture: true, passive: true })
window.addEventListener("resize", closeMenus)

/* ---------- channels ---------- */
function setChannels(name, channels) {
  const config = readPage()
  const folder = config.folders.find((item) => item.name === name)
  if (folder) {
    folder.channels = channels
    if (savePage(config)) {
      go(name)
    }
  }
}

// The add dialog names its folder: the row of the button, else the open one
export function prepareAdd(el) {
  const row = el?.closest?.("[data-folder]") || $("details.yourss-folder[open]")
  if (row) {
    $("#yourss-add").dataset.folder = row.dataset.folder
    $("#yourss-add strong").textContent = `Add a channel or a playlist to ${row.dataset.folder}`
  }
  return Boolean(row)
}

// The add form of the dialog, of an empty folder or of the start: each names its folder
const formFolder = (form) => form.dataset.folder ?? form.closest("#yourss-add, #yourss-start-page").dataset.folder
export const channelsOf = (form) => readPage().folders.find((folder) => folder.name === formFolder(form))?.channels ?? []
export const saveChannels = (form, channels) => setChannels(formFolder(form), channels)

function useDemo(el) {
  setChannels($("#yourss-start-page").dataset.folder, el.dataset.ids.split(",").slice(0, maxChannels()))
}

export async function removeChannel(el) {
  const name = el.closest("[data-folder]").dataset.folder
  if (await ask("Remove from the folder", `Remove ${el.dataset.name} from ${name}?`, "Remove")) {
    const channels = readPage().folders.find((folder) => folder.name === name)?.channels ?? []
    setChannels(name, channels.filter((id) => id !== el.dataset.id))
  }
}

// The commands of the page, merged in the `actions` table of yourss.js
export const editorActions = {
  "new-folder": newFolder,
  "rename-folder": () => openFolderDialog(menuFolder()),
  "move-folder": moveFolder,
  "remove-folder": removeFolder,
  "folder-menu": openFolderMenu,
  "page-menu": (el) => toggleMenu(el, $("#yourss-page-menu")),
  "use-demo": useDemo,
  ...shareActions,
}
