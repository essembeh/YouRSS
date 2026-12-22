/**
 * The viewer of a video (docs/specs/video-viewer.md): its video starts with the page, its channel can be added to a
 * folder of the local page, the one this browser keeps whatever page is open. Also the bookmarklet of the settings and
 * the addresses of the help page (`/watch` without a video).
 */
import { $, $$, on, tell } from "yourss/core"
import { cleanName, maxChannels, nameError, readPage, savePage } from "yourss/page"
import { play } from "yourss/player"

// A browser which forbids autoplay leaves the player waiting for a click
export function initViewer() {
  const viewer = $("[data-viewer-video]")
  if (viewer) {
    play(viewer.dataset.viewerVideo, Number(viewer.dataset.start || 0))
  }
}

const channelOf = () => $('[data-action="viewer-add"]').dataset

function folderButton({ name, channels }, channelId) {
  const button = document.createElement("button")
  button.type = "button"
  button.className = "yourss-btn yourss-viewer-folder"
  button.dataset.action = "viewer-add-to"
  button.dataset.folder = name
  button.disabled = channels.includes(channelId)
  const label = document.createElement("span")
  label.textContent = name
  const count = document.createElement("small")
  count.textContent = button.disabled ? "already there" : `${channels.length} / ${maxChannels()}`
  button.append(label, count)
  return button
}

function openAdd() {
  const dialog = $("#yourss-viewer-add")
  const { channelId } = channelOf()
  $("[data-viewer-folders]", dialog).replaceChildren(...readPage().folders.map((folder) => folderButton(folder, channelId)))
  showError("")
  dialog.showModal()
}

function showError(message) {
  const error = $("#yourss-viewer-add .yourss-add-error")
  error.textContent = message
  error.hidden = message === ""
}

// The page is read again: another tab may have changed it since the dialog was opened
function addTo(name, { create = false } = {}) {
  const { channelId, channelName } = channelOf()
  const config = readPage()
  if (create) {
    if (config.folders.some((item) => item.name.toLowerCase() === name.toLowerCase())) {
      return `The folder ${name} already exists`
    }
    config.folders.push({ name, channels: [] })
  }
  const folder = config.folders.find((item) => item.name === name)
  if (!folder) {
    return `The folder ${name} no longer exists`
  }
  if (folder.channels.includes(channelId)) {
    return `${channelName} is already in ${name}`
  }
  if (folder.channels.length >= maxChannels()) {
    return `A folder holds at most ${maxChannels()} channels and playlists: ${name} is full`
  }
  folder.channels.push(channelId)
  if (!savePage(config)) {
    return "Nothing was saved"
  }
  $("#yourss-viewer-add").close()
  tell("Added to your page", `${channelName} is in the folder ${name} of your page.`)
  return null
}

on("submit", (event) => {
  const form = event.target
  if (!form.matches(".yourss-viewer-new")) {
    return
  }
  event.preventDefault()
  const name = cleanName(form.elements.name.value)
  const problem = nameError(name) ?? addTo(name, { create: true })
  showError(problem ?? "")
  if (problem === null) {
    form.reset()
  }
})

// The bookmarklet and the addresses of the help page, from the origin the browser sees: not the server, behind a proxy
$$("[data-bookmarklet]").forEach((el) => {
  el.href = `javascript:location.href=${JSON.stringify(`${location.origin}/watch?v=`)}+encodeURIComponent(location.href)`
})
$$("[data-watch-address]").forEach((el) => {
  el.textContent = `${location.origin}/watch?v=${"withoutInput" in el.dataset ? "" : "%s"}`
})

// The commands of the viewer, merged in the `actions` table of yourss.js
export const viewerActions = {
  // Clicked here it would open YouRSS in its viewer: it is meant to be dragged
  bookmarklet: (_el, event) => {
    event.preventDefault()
    tell("Drag it to your bookmarks", "Drag Open in YouRSS to the bookmarks bar of your browser, then click it on a Youtube video.")
  },
  "viewer-add": openAdd,
  "viewer-add-to": (el) => showError(addTo(el.dataset.folder) ?? ""),
}
