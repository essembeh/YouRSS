/**
 * The page of a visitor on screen: its folders in the sidebar, their menus and dialogs. The server only ever sees the
 * channels of the folder being opened (docs/specs/landing-page.md).
 */
import { $, $$, ask, counted, on, sentence, tell } from "yourss/core"
import {
  askForTour,
  atPageAddress,
  bookmarkAsked,
  cleanName,
  folderPath,
  isOwnPage,
  linkProblem,
  portablePage,
  markDirty,
  maxChannels,
  nameError,
  newPageAddress,
  newPortable,
  pageName,
  resetFolders,
  saveShown,
  shownPage,
  sizeText,
  withPortablePage,
} from "yourss/page"
import { shareActions } from "yourss/share"

/* ---------- sidebar ---------- */

// A folder over the limit, lowered since, shows its first channels: removing some brings the others
function folderRow({ name, channels }) {
  const row = $("#yourss-folder-template").content.firstElementChild.cloneNode(true)
  const summary = $("summary", row)
  const list = $("ul", row)
  row.dataset.folder = name
  summary.title = `The latest videos of ${name}`
  summary.setAttribute("hx-get", `/htmx/folder/${encodeURIComponent(name)}?ids=${channels.slice(0, maxChannels()).join(",")}`)
  summary.setAttribute("hx-push-url", folderPath(name))
  $(".yourss-label", summary).textContent = name
  $("[data-folder-count]", row).dataset.folderCount = name
  list.id = `yourss-folder-list-${name}`
  list.dataset.folderList = name
  return row
}

// What settles brings its title, and links of its own that may be opened in a new tab
function keepPortablePage() {
  document.title = pageName(portablePage)
  $$('a[href^="/?"]').forEach((link) => link.setAttribute("href", withPortablePage(link.getAttribute("href"))))
}

// The page of the address: its name, and an address kept through the navigation
function initPortablePage() {
  document.body.dataset.pageKind = "portable"
  $$(".yourss-kind-icon use").forEach((use) => use.setAttribute("href", "#i-link"))
  $("[data-page-type]").textContent = "Portable page"
  // The history of htmx ignores the fragment: it would bring back a folder of another page
  htmx.config.historyCacheSize = 0
  $("#yourss-page-menu small").textContent = `Lives in its address, ${sizeText(portablePage)}`
  $$("a.yourss-brand").forEach((link) => (link.href = `/${location.hash}`))
  on("htmx:beforeHistoryUpdate", ({ detail }) => (detail.history.path = withPortablePage(detail.history.path)))
  on("htmx:afterSettle", keepPortablePage)
  keepPortablePage()
}

// Runs before the folder of the URL is opened: the rows it looks for must exist
export function initOwnPage() {
  if (!isOwnPage) {
    return
  }
  if (portablePage) {
    initPortablePage()
  } else if (linkProblem) {
    history.replaceState(history.state, "", location.pathname + location.search)
    tell("This page cannot be shown", `${sentence(linkProblem)} Here is yours instead.`)
  }
  // An address opened in a tab already on it only changes its fragment: the page does not load again
  window.addEventListener("hashchange", () => {
    if (!portablePage && atPageAddress() && location.search) {
      // The folder of the local page is not the one of this page
      location.replace(`/${location.hash}`)
    } else if (portablePage || atPageAddress()) {
      location.reload()
    }
  })
  // Back from an edit to a page the browser kept alive: its dialog and its folders are those of before
  window.addEventListener("pageshow", (event) => event.persisted && location.reload())
  const { name, folders } = shownPage()
  $("[data-page-name]").textContent = name
  const holder = $("#yourss-own-folders")
  holder.replaceChildren(...folders.map(folderRow))
  htmx.process(holder)
  markDirty()
  $("#yourss-bookmark-notice").hidden = !(bookmarkAsked() && portablePage)
}

// A page without any channel shows how to start, with `name` (else the first folder) as the folder to fill
export function showStart(name) {
  const start = $("#yourss-start-page")
  const { folders } = isOwnPage ? shownPage() : { folders: [] }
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

// The name dialog saves with the function it was opened with: why the name is refused, or null
let saveName = null

function openNameDialog({ title, label, value = "", ok, save, icon = "i-folder" }) {
  const dialog = $("#yourss-folder-dialog")
  const { name } = $("form", dialog).elements
  saveName = save
  $(".yourss-add-error", dialog).hidden = true
  $("strong", dialog).textContent = title
  $(".yourss-add-field use", dialog).setAttribute("href", `#${icon}`)
  $(".yourss-add-submit", dialog).textContent = ok
  name.value = value
  name.placeholder = label
  name.setAttribute("aria-label", label)
  document.body.classList.remove("menu-open")
  dialog.showModal()
  name.select()
}

const newFolder = () => openNameDialog({ title: "New folder", label: "Folder name", ok: "Create", save: (name) => saveFolderName(null, name) })

function renameFolder() {
  const value = menuFolder()
  openNameDialog({ title: `Rename ${value}`, label: "Folder name", value, ok: "Rename", save: (name) => saveFolderName(value, name) })
}

// From any page: the new one is empty and only lives in its address
function newPortablePage() {
  const dialog = $("#yourss-portable-dialog")
  const { name } = $("form", dialog).elements
  name.value = "My portable page"
  $(".yourss-add-error", dialog).hidden = true
  document.body.classList.remove("menu-open")
  dialog.showModal()
  name.select()
}

on("submit", (event) => {
  const form = event.target
  if (!form.matches(".yourss-portable-form")) {
    return
  }
  event.preventDefault()
  const name = cleanName(form.elements.name.value)
  const problem = nameError(name)
  const error = $(".yourss-add-error", form)
  error.textContent = problem ?? ""
  error.hidden = problem === null
  if (problem === null) {
    form.closest("dialog").close()
    newPortable()
    location.assign(newPageAddress(name))
  }
})

function renamePage() {
  const icon = portablePage ? "i-link" : "i-home"
  openNameDialog({ title: "Name of the page", label: "Page name", value: shownPage().name, ok: "Rename", icon, save: savePageName })
}

// A page of an address is renamed by another address: its bookmark is not changed
function savePageName(name) {
  if (nameError(name) !== null) {
    return nameError(name)
  }
  const page = shownPage()
  const named = { ...page, name }
  if (name === page.name) {
    $("#yourss-folder-dialog").close()
  } else if (!saveShown(named, portablePage ? null : openFolder())) {
    return "Nothing was saved"
  }
  return null
}

// `renamed` is the folder to rename, null for a new one
function saveFolderName(renamed, name) {
  const config = shownPage()
  const folder = config.folders.find((item) => item.name === renamed)
  const same = (item) => item !== folder && item.name.toLowerCase() === name.toLowerCase()
  if (nameError(name) !== null) {
    return nameError(name)
  }
  if (config.folders.some(same)) {
    return `The folder ${name} already exists`
  }
  if (renamed !== null && !folder) {
    return `The folder ${renamed} no longer exists`
  }
  // The same address would load nothing
  if (name === renamed) {
    $("#yourss-folder-dialog").close()
    return null
  }
  if (folder) {
    folder.name = name
  } else {
    config.folders.push({ name, channels: [] })
  }
  // The folder shown stays the one shown, under its new name when it is the one renamed
  return saveShown(config, renamed === null || openFolder() === renamed ? name : openFolder()) ? null : "Nothing was saved"
}

on("submit", (event) => {
  const form = event.target
  if (!form.matches(".yourss-folder-form")) {
    return
  }
  event.preventDefault()
  const problem = saveName(cleanName(form.elements.name.value))
  const error = $(".yourss-add-error", form)
  error.textContent = problem ?? ""
  error.hidden = problem === null
})

// Deleted in another tab
const goneFolder = (name) => tell("Nothing was saved", `The folder ${name} no longer exists.`)

function moveFolder(el) {
  const config = shownPage()
  const from = config.folders.findIndex((folder) => folder.name === menuFolder())
  const to = from + Number(el.dataset.step)
  if (from >= 0 && config.folders[to]) {
    config.folders.splice(to, 0, ...config.folders.splice(from, 1))
    saveShown(config, openFolder())
  } else if (from < 0) {
    goneFolder(menuFolder())
  }
}

async function removeFolder() {
  const name = menuFolder()
  const count = shownPage().folders.find((folder) => folder.name === name)?.channels.length ?? 0
  const what = count === 0 ? "" : ` and its ${counted(count, "subscription")}`
  if (await ask("Delete the folder", `Delete ${name}${what}?`, "Delete")) {
    const config = shownPage()
    config.folders = config.folders.filter((folder) => folder.name !== name)
    if (config.folders.length === 0) {
      resetFolders(config)
    }
    saveShown(config, openFolder() === name ? null : openFolder())
  }
}

/* ---------- menus: the page's and the folders', placed under the button that opened them ---------- */
const menuFolder = () => $("#yourss-folder-menu").dataset.folder
const MENU_BUTTONS = '[data-action="page-menu"], [data-action="folder-menu"]'

const expandedButton = () => $(`:is(${MENU_BUTTONS})[aria-expanded="true"]`)

export function closeMenus() {
  const expanded = expandedButton()
  $$(".yourss-account-menu").forEach((menu) => (menu.hidden = true))
  expanded?.setAttribute("aria-expanded", "false")
  return expanded
}

export function toggleMenu(btn, menu) {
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
  $$("button, a", menu).find((el) => el.getClientRects().length > 0 && !el.disabled)?.focus()
}

function openFolderMenu(btn) {
  const menu = $("#yourss-folder-menu")
  const name = btn.closest("[data-folder]").dataset.folder
  const names = shownPage().folders.map((folder) => folder.name)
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
export function setChannels(name, channels) {
  const config = shownPage()
  const folder = config.folders.find((item) => item.name === name)
  if (folder) {
    const first = config.folders.every((item) => item.channels.length === 0)
    folder.channels = channels
    if (saveShown(config, name) && first && channels.length > 0) {
      askForTour()
    }
  } else {
    goneFolder(name)
  }
}

function useDemo(el) {
  setChannels($("#yourss-start-page").dataset.folder, el.dataset.ids.split(",").slice(0, maxChannels()))
}

async function removeChannel(el) {
  const name = el.closest("[data-folder]").dataset.folder
  if (await ask("Remove from the folder", `Remove ${el.dataset.name} from ${name}?`, "Remove")) {
    const channels = shownPage().folders.find((folder) => folder.name === name)?.channels ?? []
    setChannels(name, channels.filter((id) => id !== el.dataset.id))
  }
}

// The commands of the page, merged in the `actions` table of yourss.js
export const editorActions = {
  "new-folder": newFolder,
  "rename-page": renamePage,
  "new-portable": newPortablePage,
  "rename-folder": renameFolder,
  "move-folder": moveFolder,
  "remove-folder": removeFolder,
  "folder-menu": openFolderMenu,
  "page-menu": (el) => toggleMenu(el, $("#yourss-page-menu")),
  "use-demo": useDemo,
  "remove-channel": removeChannel,
  ...shareActions,
}
