/**
 * The tour of a page: after its first channels, a few steps point at what the page is edited with (docs/specs/landing-page.md §7).
 */
import { $, $$, on, store } from "yourss/core"
import { closeMenus, toggleMenu } from "yourss/editor"
import { isOwnPage, tourAsked } from "yourss/page"

const tour = () => $("#yourss-tour")
const GAP = 16
const AROUND = 6
const PHONE = 900
let current = 0

const steps = () => $$("[data-target]", tour())
const targetOf = (step) => $$(step.dataset.target).find((el) => el.getClientRects().length > 0)
const clamped = (value, size, room) => Math.max(GAP, Math.min(value, room - size - GAP))

// The hole over the target, the card beside it, else under or above it
function place() {
  const target = targetOf(steps()[current])
  const hole = $(".yourss-tour-hole", tour())
  const card = $(".yourss-tour-card", tour())
  const box = target?.getBoundingClientRect() ?? new DOMRect(innerWidth / 2, innerHeight / 2)
  Object.assign(hole.style, {
    left: `${box.left - AROUND}px`,
    top: `${box.top - AROUND}px`,
    width: `${box.width + 2 * AROUND}px`,
    height: `${box.height + 2 * AROUND}px`,
  })
  const beside = box.right + GAP + AROUND
  const fits = beside + card.offsetWidth + GAP <= innerWidth
  const below = box.bottom + AROUND + GAP
  const under = below + card.offsetHeight + GAP <= innerHeight ? below : box.top - AROUND - GAP - card.offsetHeight
  card.style.left = `${fits ? beside : clamped(box.left, card.offsetWidth, innerWidth)}px`
  card.style.top = `${clamped(fits ? box.top - GAP : under, card.offsetHeight, innerHeight)}px`
}

function show(index) {
  current = index
  const all = steps()
  all.forEach((step, rank) => (step.hidden = rank !== index))
  $$(".yourss-tour-dots i", tour()).forEach((dot, rank) => dot.classList.toggle("active", rank === index))
  const last = index === all.length - 1
  $('[data-action="tour-end"]', tour()).hidden = last
  $('[data-action="tour-next"]', tour()).textContent = last ? "Done" : "Next"
  closeMenus()
  // The targets are in the sidebar, a drawer on a phone
  document.body.classList.toggle("menu-open", innerWidth < PHONE)
  if (all[index].hasAttribute("data-menu")) {
    toggleMenu($('.yourss-brand-menu'), $("#yourss-page-menu"))
  }
  targetOf(all[index])?.scrollIntoView({ block: "nearest" })
  place()
  // The drawer slides in: placed again once it is there
  Promise.allSettled($("#yourss-sidebar").getAnimations().map((animation) => animation.finished)).then(place)
  $('[data-action="tour-next"]', tour()).focus()
}

function start() {
  document.body.classList.remove("tour-asked")
  // Asked for a page already left, or a question is on screen
  if ($("dialog[open]")) {
    return
  }
  store.set("tour", "1")
  tour().showModal()
  show(0)
}

function next() {
  if (current + 1 < steps().length) {
    show(current + 1)
  } else {
    tour().close()
  }
}

// Started by the first folder shown, so that what it points at is there
export function initTour() {
  if (!isOwnPage) {
    return
  }
  tour().addEventListener("close", () => {
    closeMenus()
    document.body.classList.remove("menu-open")
  })
  window.addEventListener("resize", () => tour().open && show(current))
  if (tourAsked()) {
    document.body.classList.add("tour-asked")
    let started = false
    const once = (event) => {
      if (!started && event.detail.target?.id === "yourss-content") {
        started = true
        start()
      }
    }
    ;["htmx:afterSettle", "htmx:responseError", "htmx:sendError"].forEach((name) => on(name, once))
  }
}

export const tourActions = {
  "tour": start,
  "tour-next": next,
  "tour-end": () => tour().close(),
}
