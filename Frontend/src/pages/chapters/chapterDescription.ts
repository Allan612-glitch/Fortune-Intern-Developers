/** Clean display-only separators, including older notes from the shared directory. */
export function chapterDescription(text: string): string {
  return text
    .replace(/\s*[—–]+\s*|\s+-+\s+/g, ". ")
    .replace(/\.\s*\./g, ".")
    .replace(/^\.\s*|\.\s*$/g, "")
    .trim()
}
