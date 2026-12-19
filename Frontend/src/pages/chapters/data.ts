import type { Chapter, Executive, Founder } from "../../services/chapters"
import masterDirectory from "./masterDirectoryV7.json"

export const CHAPTER_TYPES = [
  "Public University",
  "Technical University",
  "Private / Specialised",
  "Other Institution",
] as const

export const FOUNDERS_STORAGE_KEY = "fin_found_v6"
export const BLUEPRINT_STORAGE_KEY = "fin_bp_v6"

// The owner's V7 document is the sole source of Campus Chapters.
export const CHAPTERS: Chapter[] = masterDirectory.chapters
export const DOCUMENTED_EXECUTIVES: Executive[] = masterDirectory.executives

export function restrictToDocument(directory: { chapters: Chapter[]; executives: Executive[] }) {
  const allowed = new Set(CHAPTERS.map((chapter) => chapter.id))
  const chapters = directory.chapters.filter((chapter) => allowed.has(chapter.id))
  const present = new Set(chapters.map((chapter) => chapter.id))
  return { chapters, executives: directory.executives.filter((entry) => present.has(entry.chapter)) }
}

export const ROLES: { role: string; resp: string[] }[] = [
  { role: "Campus Ambassador", resp: ["Represent FIN at the institution", "Drive campus strategy and administrative relations", "Lead chapter growth and partnerships"] },
  { role: "Chapter President", resp: ["Lead executive meetings and chapter strategy", "Align chapter goals with FIN Corporate", "Approve chapter creatives and reports"] },
  { role: "Vice President / Operations Lead", resp: ["Coordinate committees and internal workflows", "Verify figures before monthly submission", "Report placement numbers to Corporate"] },
  { role: "General Secretary", resp: ["Manage documentation, minutes and records", "Handle official correspondence", "File monthly reports with FIN Corporate"] },
  { role: "Deputy General Secretary", resp: ["Assist record keeping and administration", "Track member attendance and engagement", "Deputise in the Secretary absence"] },
  { role: "Financial Secretary & Treasurer", resp: ["Manage budget allocations and the ledger", "Track dues and issue receipts", "Prepare financial audit disclosures"] },
  { role: "PR & Communications Director", resp: ["Run communication campaigns", "Manage media partnerships and outreach", "Coordinate the chapter public voice"] },
  { role: "Media Head", resp: ["Capture live event media", "Schedule and publish content", "Publish highlights within 48 hours"] },
  { role: "Graphic Designer", resp: ["Produce flyers, decks and creatives", "Maintain the approved logo and colours", "Prepare communication templates"] },
  { role: "Programs & Training Coordinator", resp: ["Schedule every-3-weeks speaking cycles", "Run the one month skills bootcamp", "Coordinate placement drives"] },
  { role: "Chapter Patron", resp: ["Provide institutional and academic oversight", "Review escalated disciplinary matters", "Guide constitutional compliance"] },
]

export const FOUND_SEED: Founder[] = [
  { id: "f1", name: "Emmanuel Amoasi", title: "Founder & Managing Director", bio: "Founded Fortune Intern Network and leads national strategy, corporate partnerships and the campus chapter ecosystem.", email: "amoasie173@gmail.com", phone: "+233 25 703 8948", photo: null },
  { id: "f2", name: "Prof. Prince Boakye Frimpong", title: "Founding Patron", bio: "Senior academic faculty member providing institutional guidance, academic backing and administrative oversight since ratification.", email: "", phone: "+233 26 235 8269", photo: null },
  { id: "f3", name: "Mawuli Diekpor", title: "Founding General Secretary · KNUST", bio: "Kept the founding records, minutes and official correspondence of the first chapter at KNUST.", email: "", phone: "", photo: null },
  { id: "f4", name: "", title: "Founding Campus Ambassador · KNUST", bio: "Open founding seat — first institutional envoy of the network.", email: "", phone: "", photo: null },
  { id: "f5", name: "", title: "Founding Chapter President · KNUST", bio: "Open founding seat — first president of the pioneer chapter.", email: "", phone: "", photo: null },
  { id: "f6", name: "", title: "Founding Operations Lead", bio: "Open founding seat — first national operations coordinator.", email: "", phone: "", photo: null },
]

/** Eleven empty seats for one chapter. */
export function newSeatsFor(chapterId: string, idPrefix: string): Executive[] {
  const stamp = Date.now()
  return ROLES.map((r, i) => ({
    id: `${idPrefix}${stamp}${i}${idPrefix === "r" ? chapterId : ""}`,
    name: "",
    role: r.role,
    chapter: chapterId,
    status: "seat",
    email: "",
    phone: "",
    bio: "",
    resp: r.resp.slice(),
    photo: null,
  }))
}

/** The documented starting board, never a generated list for every university. */
export function buildSeats(): Executive[] {
  return DOCUMENTED_EXECUTIVES.map((entry) => ({ ...entry, resp: entry.resp.slice() }))
}

export function slug(s: string) {
  return String(s)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 40)
}

export function initials(name: string) {
  if (!name) return "FIN"
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase()
}

export function displayName(e: Executive) {
  return e.name || e.role
}

export function loadLocal<T>(key: string, fallback: T): T {
  try {
    const value = localStorage.getItem(key)
    return value ? (JSON.parse(value) as T) : fallback
  } catch {
    return fallback
  }
}

/** Returns an error message if the browser refused to save, otherwise null. */
export function saveLocal(key: string, value: unknown): string | null {
  try {
    localStorage.setItem(key, JSON.stringify(value))
    return null
  } catch (error) {
    return error instanceof Error ? error.message : "storage unavailable"
  }
}

/** Shrinks a photo to at most 900px and returns it as a JPEG data URL. */
export function processImage(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    if (file.size > 10 * 1024 * 1024) {
      reject(new Error("Image too large — keep under 10 MB"))
      return
    }
    const reader = new FileReader()
    reader.onerror = () => reject(new Error("Could not read that image"))
    reader.onload = () => {
      const img = new Image()
      img.onerror = () => reject(new Error("Could not read that image"))
      img.onload = () => {
        const max = 900
        const scale = Math.min(1, max / Math.max(img.width, img.height))
        const canvas = document.createElement("canvas")
        canvas.width = Math.round(img.width * scale)
        canvas.height = Math.round(img.height * scale)
        const context = canvas.getContext("2d")
        if (!context) {
          reject(new Error("Could not read that image"))
          return
        }
        context.drawImage(img, 0, 0, canvas.width, canvas.height)
        resolve(canvas.toDataURL("image/jpeg", 0.82))
      }
      img.src = String(reader.result)
    }
    reader.readAsDataURL(file)
  })
}
