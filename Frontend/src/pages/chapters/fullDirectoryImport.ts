import type { ChapterDirectory } from "../../services/chapters"

/** Full objects bypass legacy role guessing and replace, rather than seed, boards. */
export function parseFullDirectory(text: string): ChapterDirectory | null {
  if (!text.trim().startsWith("{")) return null
  const value = JSON.parse(text) as Record<string, unknown>
  if (!("chapters" in value)) return null
  if (!Array.isArray(value.chapters) || !value.chapters.length || value.chapters.length > 100 ||
      !Array.isArray(value.executives) || value.executives.length > 1500) {
    throw new Error("A complete directory needs chapters and executives arrays.")
  }
  const ids = new Set<string>()
  for (const c of value.chapters) {
    if (!c || typeof c !== "object" || ["id", "name", "inst", "type"].some((key) => typeof c[key] !== "string" || !c[key].trim()) ||
        ["city", "region"].some((key) => typeof c[key] !== "string") ||
        (c.notes !== undefined && typeof c.notes !== "string") || ids.has(c.id)) {
      throw new Error("Chapter details are incomplete or IDs are duplicated.")
    }
    ids.add(c.id)
  }
  const executiveIds = new Set<string>()
  for (const e of value.executives) {
    if (!e || typeof e !== "object" || !ids.has(e.chapter) || executiveIds.has(e.id) ||
        ["id", "role"].some((key) => typeof e[key] !== "string" || !e[key].trim()) ||
        ["name", "email", "phone", "bio"].some((key) => typeof e[key] !== "string") ||
        !["active", "seat"].includes(e.status) || !Array.isArray(e.resp) || e.resp.some((r: unknown) => typeof r !== "string") ||
        (e.photo !== null && (typeof e.photo !== "string" || !e.photo.startsWith("data:image/jpeg;base64,")))) {
      throw new Error("Executive details are invalid, duplicated, or refer to an absent chapter.")
    }
    executiveIds.add(e.id)
  }
  return value as unknown as ChapterDirectory
}
