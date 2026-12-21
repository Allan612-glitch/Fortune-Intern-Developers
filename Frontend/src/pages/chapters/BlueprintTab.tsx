import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import {
  Camera,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Download,
  Printer,
} from "lucide-react"
import "./chapters.css"
import { ART, META, SLOTS, type PosterKey } from "./art"
import memberPhoto from "../../assets/blueprint-member.jpg"
import speakPhoto from "../../assets/blueprint-speaking.jpg"
import skillPhoto from "../../assets/blueprint-skills.jpg"
import teePhoto from "../../assets/blueprint-shirt.jpg"
import blueprintLogo from "../../assets/blueprint-logo-transparent.png"
import {
  listSiteImages,
  prepareSiteImage,
  removeSiteImage,
  uploadSiteImage,
  type SiteImageSlot,
} from "../../services/siteImages"
import { getSlideDefs, type Photos, type SlideDef } from "./BlueprintSlides"
import { darkBar } from "./styles"
import { Modal } from "./ui"
import type { ToastFn } from "./useChaptersData"

const POSTER_KEYS = Object.keys(META) as PosterKey[]

// Photos that ship with the site. Every visitor sees these until an admin
// uploads a replacement (see Frontend/PHOTO_CREDITS.md for the sources).
const BUILT_IN_PHOTOS: Photos = { member: memberPhoto, speak: speakPhoto, skill: skillPhoto, tee: teePhoto }

/** The shared, admin-managed image slot for a Blueprint picture. */
const slotFor = (key: PosterKey) => `blueprint-${key}` as SiteImageSlot

function blobToDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error("Could not read that image"))
    reader.onload = () => resolve(String(reader.result))
    reader.readAsDataURL(blob)
  })
}

/**
 * Loads an uploaded photo into the page itself so it can be captured when the
 * ready-made downloads are refreshed. Falls back to the plain address.
 */
async function inlinePhoto(url: string): Promise<string> {
  try {
    const response = await fetch(url)
    if (!response.ok) return url
    return await blobToDataUrl(await response.blob())
  } catch {
    return url
  }
}

function SlideFrame(props: { def: SlideDef; index: number; total: number; active: boolean }) {
  const { def, index, total, active } = props
  return (
    <section className={`slide${def.dark ? " dark" : ""}${active ? " active" : ""}`}>
      <div className="wm" aria-hidden="true"><img src={blueprintLogo} alt="" /></div>
      <header className="s-head">
        <span className="s-logo">
          <img className="s-brand-logo" src={blueprintLogo} alt="Fortune Intern Network" />
        </span>
        <span className="s-kick">{def.kick}</span>
      </header>
      {def.body}
      <footer className="s-foot">
        <span>Fortune Intern Network · Bridging Dreams and Careers</span>
        <span>
          Page {index + 1} of {total}
        </span>
      </footer>
    </section>
  )
}

const toolBtn = "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[11.5px] font-bold whitespace-nowrap disabled:cursor-wait disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
const downloadOption = "flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left text-sm font-bold text-primary hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"

export default function BlueprintTab(props: {
  active: boolean
  isAdmin: boolean
  toast: ToastFn
}) {
  const { active, isAdmin, toast } = props
  // Photos uploaded by admins. They are stored on the server, so every visitor sees them.
  const [uploaded, setUploaded] = useState<Photos>({})
  const [savingKey, setSavingKey] = useState<PosterKey | null>(null)
  const photos = useMemo<Photos>(() => ({ ...BUILT_IN_PHOTOS, ...uploaded }), [uploaded])
  const [cur, setCur] = useState(0)
  const [downloadOpen, setDownloadOpen] = useState(false)
  const [dialog, setDialog] = useState<"insert" | null>(null)
  const stageRef = useRef<HTMLDivElement>(null)
  const touchStart = useRef<number | null>(null)
  const downloadMenuRef = useRef<HTMLDivElement>(null)
  const downloadButtonRef = useRef<HTMLButtonElement>(null)

  const slides = useMemo(() => getSlideDefs(photos), [photos])
  const total = slides.length

  useEffect(() => {
    let active = true
    listSiteImages()
      .then(async (bySlot) => {
        const found: Photos = {}
        await Promise.all(
          POSTER_KEYS.map(async (key) => {
            const url = bySlot[slotFor(key)]
            if (url) found[key] = await inlinePhoto(url)
          }),
        )
        // Keep anything the admin changed while this was loading.
        if (active) setUploaded((current) => ({ ...found, ...current }))
      })
      .catch(() => {
        // The built-in pictures stay if the shared photos cannot be loaded.
      })
    return () => {
      active = false
    }
  }, [])

  // Show every page from the top when you move to it.
  useEffect(() => {
    const slide = stageRef.current?.querySelectorAll<HTMLElement>(".slide")[cur]
    const body = slide?.querySelector<HTMLElement>(".s-body")
    if (body) body.scrollTop = 0
  }, [cur])

  const go = useCallback(
    (index: number) => setCur(Math.max(0, Math.min(total - 1, index))),
    [total],
  )

  useEffect(() => {
    if (!downloadOpen) return
    downloadMenuRef.current?.querySelector<HTMLElement>("[data-download-option]")?.focus()
    const onPointerDown = (event: PointerEvent) => {
      if (!downloadMenuRef.current?.contains(event.target as Node)) setDownloadOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDownloadOpen(false)
        downloadButtonRef.current?.focus()
      }
    }
    document.addEventListener("pointerdown", onPointerDown)
    document.addEventListener("keydown", onKeyDown)
    return () => {
      document.removeEventListener("pointerdown", onPointerDown)
      document.removeEventListener("keydown", onKeyDown)
    }
  }, [downloadOpen])

  // Keyboard: arrows or space turn pages, P prints (only while this tab is open).
  useEffect(() => {
    if (!active || downloadOpen) return
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null
      const tag = target?.tagName ?? ""
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return
      if (tag === "BUTTON" && event.key === " ") return
      if (document.querySelector('[role="dialog"]')) return
      if (event.key === "ArrowRight" || event.key === " ") {
        event.preventDefault()
        setCur((c) => Math.min(total - 1, c + 1))
      } else if (event.key === "ArrowLeft") {
        event.preventDefault()
        setCur((c) => Math.max(0, c - 1))
      } else if (event.key === "p" || event.key === "P") {
        window.print()
      }
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [active, total, downloadOpen])

  const choosePhoto = (key: PosterKey, input: HTMLInputElement) => {
    const file = input.files?.[0]
    input.value = ""
    if (!file || !isAdmin || savingKey) return
    setSavingKey(key)
    prepareSiteImage(file)
      .then(async (prepared) => {
        await uploadSiteImage(slotFor(key), prepared.blob, prepared.filename)
        const data = await blobToDataUrl(prepared.blob)
        setUploaded((current) => ({ ...current, [key]: data }))
        toast("Photo saved — everyone now sees it")
      })
      .catch((error: unknown) => {
        toast(error instanceof Error ? error.message : "Could not save that image")
      })
      .finally(() => setSavingKey(null))
  }

  const revertPhoto = (key: PosterKey) => {
    if (!isAdmin || savingKey) return
    setSavingKey(key)
    removeSiteImage(slotFor(key))
      .then(() => {
        setUploaded((current) => {
          const next = { ...current }
          delete next[key]
          return next
        })
        toast("Original picture restored for everyone")
      })
      .catch((error: unknown) => {
        toast(error instanceof Error ? error.message : "Could not remove that image")
      })
      .finally(() => setSavingKey(null))
  }

  return (
    <div
      onTouchStart={(event) => {
        touchStart.current = event.touches[0]?.clientX ?? null
      }}
      onTouchEnd={(event) => {
        const start = touchStart.current
        touchStart.current = null
        const end = event.changedTouches[0]?.clientX
        if (start === null || end === undefined) return
        const distance = end - start
        if (Math.abs(distance) > 50) go(cur + (distance < 0 ? 1 : -1))
      }}
    >
      <div
        className={`sticky ${isAdmin ? "top-[107px]" : "top-[123px]"} z-30 flex items-center justify-between gap-3 border-b border-accent/20 px-4 py-2.5 sm:px-6 print:hidden ${darkBar}`}
      >
        <span className="hidden text-xs font-extrabold uppercase tracking-[0.14em] text-slate-300 md:block">
          <b className="text-accent">FIN</b> Campus Chapter Blueprint &amp; SOP · {total} pages
        </span>
        <span className="flex flex-wrap gap-1.5">
          {isAdmin ? (
            <button
              type="button"
              onClick={() => setDialog("insert")}
              className={`${toolBtn} border border-accent bg-white text-primary`}
            >
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              Insert Photo
            </button>
          ) : null}
          <div ref={downloadMenuRef} className="relative">
            <button
              ref={downloadButtonRef}
              type="button"
              aria-expanded={downloadOpen}
              aria-controls="blueprint-download-options"
              onClick={() => setDownloadOpen((open) => !open)}
              className={`${toolBtn} bg-accent text-primary hover:bg-amber-300`}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Download
              <ChevronDown className={`h-3.5 w-3.5 transition-transform ${downloadOpen ? "rotate-180" : ""}`} aria-hidden="true" />
            </button>
            {downloadOpen ? (
              <div
                id="blueprint-download-options"
                aria-label="Download options"
                className="absolute left-0 top-full z-50 mt-2 w-44 rounded-xl border border-border bg-white p-1.5 shadow-xl sm:left-auto sm:right-0"
              >
                <a
                  href="/downloads/FIN_Campus_Blueprint_SOP.pdf"
                  download="FIN_Campus_Blueprint_SOP.pdf"
                  data-download-option
                  onClick={() => {
                    setDownloadOpen(false)
                    toast(`PDF download started — ${total} pages`)
                  }}
                  className={downloadOption}
                >
                  PDF
                </a>
                <a
                  href="/downloads/FIN_Campus_Blueprint_SOP.pptx"
                  download="FIN_Campus_Blueprint_SOP.pptx"
                  data-download-option
                  onClick={() => {
                    setDownloadOpen(false)
                    toast(`PowerPoint download started — ${total} slides`)
                  }}
                  className={downloadOption}
                >
                  PPTX
                </a>
                <button
                  type="button"
                  data-download-option
                  onClick={() => {
                    setDownloadOpen(false)
                    window.print()
                  }}
                  className={downloadOption}
                >
                  <Printer className="h-4 w-4" aria-hidden="true" />
                  Print
                </button>
              </div>
            ) : null}
          </div>
        </span>
      </div>

      <div className="h-1 bg-accent transition-all print:hidden" style={{ width: `${((cur + 1) / total) * 100}%` }} />

      <div ref={stageRef} className="bp-stage">
        {slides.map((def, index) => (
          <SlideFrame key={index} def={def} index={index} total={total} active={index === cur} />
        ))}
      </div>

      <div className={`flex items-center justify-center gap-3 p-4 print:hidden ${darkBar}`}>
        <button
          type="button"
          aria-label="Previous page"
          disabled={cur === 0}
          onClick={() => go(cur - 1)}
          className="flex h-11 w-11 items-center justify-center rounded-full bg-accent text-lg font-black text-primary disabled:opacity-35"
        >
          <ChevronLeft className="h-5 w-5" aria-hidden="true" />
        </button>
        <span className="rounded-full bg-white/10 px-3.5 py-2 font-mono text-[13px] font-bold text-white">
          {cur + 1} / {total}
        </span>
        <button
          type="button"
          aria-label="Next page"
          disabled={cur === total - 1}
          onClick={() => go(cur + 1)}
          className="flex h-11 w-11 items-center justify-center rounded-full bg-accent text-lg font-black text-primary disabled:opacity-35"
        >
          <ChevronRight className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      {dialog === "insert" && isAdmin ? (
        <Modal
          title="Insert Real Photos"
          description="Replace any picture with your own photo. It is saved for every visitor. The ready-made downloads are refreshed separately when Blueprint pages or photos change."
          onClose={() => setDialog(null)}
        >
          <div>
            {SLOTS.map((slot) => {
              const photo = photos[slot.k]
              return (
                <div key={slot.k} className="mb-2.5 flex items-center gap-3 rounded-xl border border-border p-2.5">
                  <span className="h-14 w-14 shrink-0 overflow-hidden rounded-lg bg-secondary">
                    {photo ? (
                      <img src={photo} alt="" className="h-full w-full object-cover" />
                    ) : (
                      <span className="block h-full w-full [&>svg]:h-full [&>svg]:w-full" dangerouslySetInnerHTML={{ __html: ART[slot.k] }} />
                    )}
                  </span>
                  <span className="min-w-0 flex-1">
                    <b className="block text-sm text-primary">{slot.n}</b>
                    <span className="text-xs text-muted-foreground">Page {slot.pg}</span>
                  </span>
                  <span className="flex shrink-0 gap-1.5">
                    <label className={`rounded-lg bg-secondary px-3 py-2 text-xs font-bold text-primary hover:bg-muted ${savingKey ? "cursor-wait opacity-50" : "cursor-pointer"}`}>
                      {savingKey === slot.k ? "Saving…" : "Choose"}
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        disabled={savingKey !== null}
                        className="hidden"
                        onChange={(event) => choosePhoto(slot.k, event.currentTarget)}
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => revertPhoto(slot.k)}
                      disabled={savingKey !== null || !uploaded[slot.k]}
                      className="rounded-lg bg-red-50 px-3 py-2 text-xs font-bold text-red-700 hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Revert
                    </button>
                  </span>
                </div>
              )
            })}
          </div>
          <button
            type="button"
            onClick={() => setDialog(null)}
            className="mt-2 w-full rounded-xl bg-accent py-3 text-sm font-bold text-accent-foreground hover:bg-amber-300"
          >
            Done
          </button>
        </Modal>
      ) : null}
    </div>
  )
}
