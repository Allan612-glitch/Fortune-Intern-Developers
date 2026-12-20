import { it as test } from "node:test"
import assert from "node:assert/strict"
import { chapterDescription } from "./chapterDescription"

test("chapter descriptions from the live directory have no separator dashes", () => {
  assert.equal(chapterDescription("Active Chapter Executive Team — Chapter Executive Board — Executive team details ready. — Ready for submission"), "Active Chapter Executive Team. Chapter Executive Board. Executive team details ready. Ready for submission")
  assert.equal(chapterDescription("Upcoming Chapter Leadership — Upcoming Chapter Status — Scheduled for future chapter launch. — Pending establishment"), "Upcoming Chapter Leadership. Upcoming Chapter Status. Scheduled for future chapter launch. Pending establishment")
  assert.equal(chapterDescription("Team - Board – Ready"), "Team. Board. Ready")
})

test("chapter description cleanup preserves ordinary hyphenated words and plain notes", () => {
  assert.equal(chapterDescription("Student-led team — On-campus support"), "Student-led team. On-campus support")
  assert.equal(chapterDescription("Pending establishment"), "Pending establishment")
})
