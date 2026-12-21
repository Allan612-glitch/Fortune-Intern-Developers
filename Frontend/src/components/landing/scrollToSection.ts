// Moves the page to a landing section and makes sure it really arrives.
//
// The normal animated scroll is tried first. Some browsers start it and then
// drop it part-way (or never start it), which leaves a button looking dead.
// So once the page has stopped moving we check where it landed and, if the
// section is not in place, jump straight to it. A visitor who starts scrolling
// by hand is left alone.
export function scrollToSection(id: string) {
  const target = document.getElementById(id)
  if (!target) return

  const distance = () =>
    target.getBoundingClientRect().top -
    (parseFloat(window.getComputedStyle(target).scrollMarginTop) || 0)

  try {
    target.scrollIntoView({ block: "start" })
  } catch {
    target.scrollIntoView()
  }

  const userEvents = ["wheel", "touchstart", "keydown", "pointerdown"] as const
  let last = window.scrollY
  let still = 0
  let checks = 0

  const stop = () => {
    window.clearInterval(timer)
    userEvents.forEach((name) => window.removeEventListener(name, stop))
  }

  const timer = window.setInterval(() => {
    checks += 1
    if (window.scrollY !== last && checks < 80) {
      last = window.scrollY
      still = 0
      return
    }
    still += 1
    if (still < 3 && checks < 80) return
    stop()
    const remaining = distance()
    if (Math.abs(remaining) > 4) {
      window.scrollTo({ top: window.scrollY + remaining, behavior: "instant" })
    }
  }, 100)

  userEvents.forEach((name) => window.addEventListener(name, stop, { passive: true }))
}
