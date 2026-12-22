/**
 * The add form of the page of a visitor, in its dialog, in an empty folder and on the start: what is typed is resolved by
 * the server to ids, kept by yourss-editor.js (docs/specs/landing-page.md §3).
 */
import { $, on, tell } from "yourss/core"
import { setChannels } from "yourss/editor"
import { isOwnPage, maxChannels, shownPage } from "yourss/page"

// Each form names its folder
const formFolder = (form) => form.dataset.folder ?? form.closest("#yourss-add, #yourss-start-page").dataset.folder

function showAddError(form, message) {
  const error = $(".yourss-add-error", form)
  error.textContent = message
  error.hidden = message === ""
}

// What one entry of the form names: its id and name, or why there is none
async function resolveEntry(entry) {
  const response = await fetch(`/api/resolve?q=${encodeURIComponent(entry)}`)
  // An unexpected failure of the server has no JSON body
  const body = await response.json().catch(() => ({}))
  if (response.status >= 500) {
    throw new Error(`The server failed (error ${response.status}), try again`)
  }
  return response.ok ? body : { problem: typeof body.detail === "string" ? body.detail : `${entry} is not valid` }
}

// The server resolves each entry, one at a time, to a channel or playlist id, the browser saves them together.
async function addChannels(form) {
  const entries = [...new Set(form.elements.q.value.split(/[\s,]+/).filter(Boolean))]
  if (entries.length === 0 || form.classList.contains("is-busy")) {
    return
  }
  const limit = maxChannels()
  const tooMany = `A folder holds at most ${limit} channels and playlists`
  if (entries.length > limit) {
    showAddError(form, `${tooMany}: this list has ${entries.length}`)
    return
  }
  const submit = $(".yourss-add-submit", form)
  const label = submit.textContent
  // The dialog closed while a list is resolved: nothing is added
  let closed = false
  form.closest("dialog")?.addEventListener("close", () => (closed = true), { once: true })
  form.classList.add("is-busy")
  showAddError(form, "")
  try {
    const found = new Map()
    const failed = []
    for (const [index, entry] of entries.entries()) {
      if (entries.length > 1) {
        submit.textContent = `${index + 1} / ${entries.length}`
      }
      // oxlint-disable-next-line no-await-in-loop -- one request to Youtube at a time
      const { id, name, problem } = await resolveEntry(entry)
      if (closed) {
        return
      }
      if (problem) {
        failed.push({ entry, problem })
      } else {
        found.set(id, name)
      }
    }
    const folder = formFolder(form)
    const channels = shownPage().folders.find(({ name }) => name === folder)?.channels ?? []
    const added = [...found.keys()].filter((id) => !channels.includes(id))
    const failures = failed.map(({ entry }) => entry).join(", ")
    if (added.length === 0) {
      const known = found.size === 1 ? `${[...found.values()][0]} is already in this folder` : "They are already in this folder"
      const problem = entries.length === 1 ? failed[0]?.problem : failures && `Nothing found for ${failures}`
      showAddError(form, problem || known)
    } else if (channels.length + added.length > limit) {
      showAddError(form, `${tooMany}: remove ${channels.length + added.length - limit} first`)
    } else {
      if (failed.length > 0) {
        await tell("Not everything was added", `Nothing found for ${failures}. The rest (${added.length}) is added.`)
      }
      setChannels(folder, [...channels, ...added])
    }
  } catch (error) {
    // fetch fails with a TypeError
    showAddError(form, error instanceof TypeError ? "The server cannot be reached" : error.message)
  } finally {
    submit.textContent = label
    form.classList.remove("is-busy")
  }
}

// The add dialog names its folder: the row of the button, else the open one
export function openAddDialog(el) {
  const row = el?.closest?.("[data-folder]") || $("details.yourss-folder[open]")
  const dialog = $("#yourss-add")
  if (isOwnPage && row) {
    dialog.dataset.folder = row.dataset.folder
    $("strong", dialog).textContent = `Add a channel or a playlist to ${row.dataset.folder}`
    dialog.showModal()
    $("input", dialog).focus()
  }
}

on("input", (event) => {
  // Typing again clears the error of the previous attempt
  const form = event.target.closest(".yourss-add-form")
  if (form) {
    showAddError(form, "")
  }
})

// A field of one line drops the line breaks of what is pasted: a list of one id per line would be glued
on("paste", (event) => {
  const text = event.clipboardData?.getData("text/plain").trim() ?? ""
  const field = event.target
  if (field.matches?.('.yourss-add-form input[name="q"]') && /[\r\n]/.test(text)) {
    event.preventDefault()
    field.setRangeText(text.replace(/\s+/g, " "), field.selectionStart, field.selectionEnd, "end")
    showAddError(field.form, "")
  }
})

on("submit", (event) => {
  if (event.target.matches(".yourss-add-form:not(.yourss-folder-form, .yourss-viewer-new)")) {
    event.preventDefault()
    addChannels(event.target)
  }
})

export const addActions = {
  "add-channel": openAddDialog,
  // An example goes in the field, ready to be submitted
  "add-example": (el) => {
    const form = el.closest("form")
    form.elements.q.value = el.textContent.trim()
    form.elements.q.focus()
    showAddError(form, "")
  },
}
